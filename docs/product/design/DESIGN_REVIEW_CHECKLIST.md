# Design review checklist

Every new UI feature must pass before it is called done.

### Architecture

- [ ] Existing components inspected
- [ ] Design system followed
- [ ] No Tailwind / new CSS framework / unnecessary deps

### Visual

- [ ] Typography roles from TYPOGRAPHY.md
- [ ] Spacing from SPACING.md
- [ ] Semantic colors (`var(--color-*)` or `.up`/`.down`)
- [ ] No extra decoration (shadows, gradients, emoji)

### Analytics

- [ ] Existing data displayed (no invented series)
- [ ] Metric meaning unchanged
- [ ] Units clear
- [ ] Precision via `lib/format.ts` (or documented exception)

### Charts

- [ ] Approved type for the question
- [ ] Title, axes/units, tooltip or summary
- [ ] Empty + loading
- [ ] Responsive; tokens only (no one-off light theme)

### Tables

- [ ] Numeric alignment plan
- [ ] Sort/filter if claimed
- [ ] Density matches product
- [ ] Not 30 columns by default

### UX

- [ ] Hierarchy, nav placement
- [ ] Loading, empty, error

### Accessibility

- [ ] Keyboard
- [ ] Focus visible
- [ ] Contrast
- [ ] Color not sole indicator

### Safety

- [ ] No business logic / analytics calculation / risk logic / API contract change
