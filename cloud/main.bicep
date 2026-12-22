// The Listening Point in the cloud: storage for the frames and a job that draws a day of them.
//
//   bash cloud/deploy.sh
//
// NOT deployed by CI: from the laptop, by the subscription's Owner, into its own resource group.
//
// What it costs: storage, a few cents a month. The job runs inside the Container Apps free grant (180,000
// vCPU-seconds and 360,000 GiB-seconds a month per subscription). What holds it there is replicaTimeout
// below and the month's count in cloud/render_day.py, not the budget, which only sends an email.
//
// No key exists anywhere: the account refuses shared keys, the job reaches it with its own identity, and
// the Mac signs in as an app registration that may read the frames, write the shore and start the job.

param location string = resourceGroup().location

@description('Microsoft\'s copy of the stock Python image; bootstrap.py loads our code into it from app/')
param image string = 'mcr.microsoft.com/mirror/docker/library/python:3.9-slim-bookworm'

@description('Object id of the service principal the Mac signs in as')
param macPrincipalId string

@description('The owner\'s Entra object id: az ad signed-in-user show --query id -o tsv')
param ownerObjectId string

@description('Where the budget alert goes')
param alertEmail string

@description('First day of the month the budget starts in')
param budgetStart string = '${utcNow('yyyy-MM')}-01'

var blobDataReader = '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'
var blobDataContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
var jobsOperator = 'b9a307c4-5aa3-4b52-ba60-2b17c136cd7b'

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'stlp${uniqueString(resourceGroup().id, location)}'
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    accessTier: 'Hot'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    defaultToOAuthAuthentication: true
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource blobs 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource days 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'days'
}

resource shore 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'shore'
}

resource app 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'app'
}

resource state 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'state'
}

// A day's frames are of no use once it is over; the Mac keeps its own copy of yesterday.
resource lifecycle 'Microsoft.Storage/storageAccounts/managementPolicies@2023-05-01' = {
  parent: storage
  name: 'default'
  properties: {
    policy: {
      rules: [
        {
          name: 'old-days'
          type: 'Lifecycle'
          definition: {
            filters: {
              blobTypes: ['blockBlob']
              prefixMatch: ['days/']
            }
            actions: {
              baseBlob: {
                delete: {
                  daysAfterModificationGreaterThan: 4
                }
              }
            }
          }
        }
      ]
    }
  }
}

// No log destination: the job keeps its log beside the frames.
resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-listening-point'
  location: location
  properties: {
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
  }
}

resource job 'Microsoft.App/jobs@2024-03-01' = {
  name: 'job-listening-point'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    environmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Schedule'
      scheduleTriggerConfig: {
        cronExpression: '0 16,17 * * *' // UTC; SCHEDULED in render_day.py. The second finishes what the first could not
        parallelism: 1
        replicaCompletionCount: 1
      }
      replicaTimeout: 1320 // RUN_MAX in render_day.py: the hard stop on what a run can use
      replicaRetryLimit: 0
    }
    template: {
      containers: [
        {
          name: 'render'
          image: image
          command: ['python', '-c', loadTextContent('bootstrap.py')]
          resources: {
            cpu: json('4.0')
            memory: '8Gi'
          }
          env: [
            {
              name: 'BLOBS'
              value: storage.properties.primaryEndpoints.blob
            }
          ]
        }
      ]
    }
  }
}

resource jobWrites 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: storage
  name: guid(storage.id, job.id, blobDataContributor)
  properties: {
    principalId: job.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', blobDataContributor)
  }
}

resource macReadsDays 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: days
  name: guid(days.id, macPrincipalId, blobDataReader)
  properties: {
    principalId: macPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', blobDataReader)
  }
}

resource macWritesShore 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: shore
  name: guid(shore.id, macPrincipalId, blobDataContributor)
  properties: {
    principalId: macPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', blobDataContributor)
  }
}

resource macStartsJob 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: job
  name: guid(job.id, macPrincipalId, jobsOperator)
  properties: {
    principalId: macPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', jobsOperator)
  }
}

resource ownerWrites 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: storage
  name: guid(storage.id, ownerObjectId, blobDataContributor)
  properties: {
    principalId: ownerObjectId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', blobDataContributor)
  }
}

resource budget 'Microsoft.Consumption/budgets@2023-11-01' = {
  name: 'budget-listening-point'
  properties: {
    category: 'Cost'
    amount: 1
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: budgetStart
    }
    notifications: {
      half: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 50
        contactEmails: [alertEmail]
      }
      all: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 100
        contactEmails: [alertEmail]
      }
    }
  }
}

output account string = storage.name
output blobUrl string = storage.properties.primaryEndpoints.blob
output jobId string = job.id
