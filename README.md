# framebox

Our own shadcn component registry. Agents install from it through the shadcn MCP server, then adapt the code to the project.

## Use it in a project

Merge the `registries` object from [`components-registries.json`](components-registries.json) into the project's `components.json`. The shadcn MCP only searches registries listed there; that file adds framebox plus Magic UI, React Bits, Motion Primitives and Aceternity.

Then `npx shadcn@latest add @framebox/email-capture`, or ask an agent ("add the framebox email capture").

## Use it from a project without React

`components.json` here lists every registry, so the CLI works from any folder with `-c ~/src/framebox`:
`npx shadcn@latest search @framebox -q "<words>" -c ~/src/framebox` and `npx shadcn@latest view @framebox/<item> -c ~/src/framebox`.
Read the item's markup and styles and rebuild it in the project's own stack. Never add React for it.

## Add a component

1. Put the file in `registry/framebox/<name>/<name>.tsx`. Import shadcn primitives from `@/components/ui/...`.
2. Add an item to `registry.json` (name, type, title, description, `registryDependencies`, `files`).
3. Run `npx shadcn@latest build` and commit `public/r` with it. The served files are the built JSON.

## Items

- `email-capture`: waitlist or newsletter signup that posts `{ email }` to an endpoint.
- `testimonial-card`: quote card with avatar, name, role and optional stars.
