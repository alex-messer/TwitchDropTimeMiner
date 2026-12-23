# Design tokens

The web interface uses the design tokens of Twitch, all of them in `frontend/src/tokens.css`.
Twitch doesn't publish the values, so not all of them have the same origin:

| Origin | What |
| --- | --- |
| [Published by Twitch](https://blog.twitch.tv/en/2019/12/03/beyond-purple/) | The structure: CSS variables, a dark and a light theme, the layers body, base, alt and alt 2, and a contrast of at least WCAG AA for all texts |
| Read from the website by others ([dark](https://www.webdesignhot.com/design.md/twitch/), [light](https://www.shadcn.io/design/twitch/raw)) | Most names, the purple, gray, link, green and yellow colors of the dark theme, the base and alt 2 layers, links and texts of the light theme, the font Inter, font sizes, radii, the button height |
| Known values, not found in a source | The body of the light theme `#f7f7f8`, the error text of the dark theme `#ff8280`, the input border of the light theme `#848494`, the secondary buttons of the dark theme, the 5 px steps of the spacing |
| Our own | `--color-background-selected`, `--color-background-progress`, `--color-background-alert`, `--color-fill-*`, the names of the font sizes, spaces and button sizes, the green, yellow and red texts of the light theme |

None of the values were compared with the current style sheet of Twitch.

## Differences to Twitch

- Input borders are `#898997` in the dark theme, as the darker gray doesn't reach the 3:1 needed for
  controls. The green, yellow and red texts of the light theme are darker for the same reason.
- Headings use Inter as well. Roobert, the font Twitch uses for them, needs a paid license.
- Neither the logo nor other graphics of Twitch are used.

Inter is bundled under the SIL Open Font License, see `frontend/public/inter-license.txt`.

## Changing them

- Components only use the variables. A new color needs a value in both themes.
- `BACKGROUNDS` in `webui.py` has to match `--color-background-body`, a test checks this.
