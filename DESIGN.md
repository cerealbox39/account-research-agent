# Account Cracker design system

Account Cracker helps reps research an account, identify decision makers, and act on evidence. A rep should be able to scan a finding, identify its source and choose the next action. GTM engineers need denser operational tables with comparable values and clear status.

Use the documentation surfaces in the Mintlify reference as the model for compact spacing, fine dividers, and readable hierarchy. Account Cracker supplies the visual identity: its cracker mark, blue actions, graphite text, neutral surfaces, self-hosted Inter and existing textured wallpaper. The wallpaper keeps its current image, tint, fixed placement and cover sizing.

## Implementation

The shared stylesheet is [tokens.css](agent/static/tokens.css). It loads before the app and editor styles. Use these custom properties in components. A new visual role belongs here and in the token file together.

| Type role | Token | Default | Use |
| --- | --- | --- | --- |
| Page title | `--type-title` | 28px | Current account or screen |
| Section | `--type-section` | 20px | Major report sections and metrics |
| Subheading | `--type-subheading` | 16px | Card headings, contacts, field groups |
| Body | `--type-body` | 14px | Findings, form values, table values |
| Caption | `--type-caption` | 12px | Sources, dates, labels, navigation |

The scale uses rem units so browser text preferences apply. Use regular 400 for prose, medium 500 for controls, and semibold 600 for emphasis. Use semantic HTML according to document structure. Keep links and supporting metadata readable at caption size.

## Surfaces and colour

Use `--ink` for primary text, `--on-background` over wallpaper, and `--muted` for secondary text. Use `--surface` for reading panels, `--line` for dividers, and `--soft` for secondary controls. Reserve `--blue` for actions and focus, `--link` for destinations and `--tint` for selection. Green, amber and red indicate explicit states with a text label. Use the existing light palette across the editor as well.

## Layout and components

- **Spacing.** Work on a 4px grid. Use 4–8px between a label and value, 12–16px between related items, and 20–32px between sections. Align section headings, content and actions to the same inset.
- **Panels.** Use a 1px hairline and 12px card radius. Mark a new subsection with a heading or divider. Reserve elevation for surfaces that need separation from the wallpaper or sit above another surface.
- **Controls.** Compact buttons start at 32px, standard fields at 40px and mobile touch controls target 44px. Use an 8px control radius for fields. Keep the established pill silhouette for buttons and status controls. Preserve keyboard focus, pressed states, labels and errors.
- **Icons.** Use existing outline icons in currentColor. The default size is 18px, dense annotations use 14px, and the standard stroke is 1.5. Center the graphic within its control. Icon-only actions need an accessible name.
- **Reports and tables.** Give each major section a distinct heading. Use the Snapshot grid for comparable facts and tables for repeated records. Keep sources beside claims. On small screens preserve labels, reading order and access to every column.
- **Copy.** Keep information that changes a decision or explains evidence, status, approval or recovery. Remove sentences that only repeat the heading. Use one clear action label per task.

## Review

Check a populated report, a form, and a dense operational screen at desktop and phone widths. Inspect text hierarchy, line wrapping, focus, tap targets, overlay positioning and repeated instructions. Compare like components across screens. Run the UI regression suite before publishing.
