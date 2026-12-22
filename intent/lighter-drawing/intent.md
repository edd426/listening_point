# Intent: lighter drawing

Evan, 2026-12-22, on what the render costs his laptop: "What about the drawing being less detailed so it still
looks incredible but there's not as much to draw. As in simplifying the whole project while trying to
sacrifice as little as possible about the beauty?"

**What was measured.** The cost is in how many frames there are and how big they are, not in any one thing
drawn. So nothing leaves the scene:

- **2560 x 1600**, the screen's own pixels, instead of 2880 x 1800, which macOS shrinks. JPEG quality 85, was 90.
- **A frame every two minutes** instead of every one. The tower's clock moves in two-minute steps.
- **The lamp is sent, not drawn.** It lit a patch of 1.4% of the frame and made the whole evening render again
  (most of about 5,000 frames between 2026-11-29 and 12-22). Evan: "I honestly don't even notice the different
  between a lamp lighting and a non-lamp lighting." The renderer keeps `--lamp`.

Estimated together: 55% less to draw, and about 0.26 GB a day, was 0.9.

**His go** on the look test (`out/look/lighter-drawing/`, 14:00 and 20:00 on 2026-12-22, both ways at the
screen's size): "The comparisons look the same, in other words great. Yes, I'm okay with drawing at real size
and also every two minutes."

The shore kit's reference set stays at 2880 x 1800 (`shorekit/SCHEMA.md`); the renderer scales its objects.
