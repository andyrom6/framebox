# framebox

Our own shadcn component registry. Agents install from it through the shadcn MCP server, then adapt the code to the project.

## Use it in a project

Add to the project's `components.json`:

```json
{ "registries": { "@framebox": "https://raw.githubusercontent.com/andyrom6/framebox/main/public/r/{name}.json" } }
```

Then `npx shadcn@latest add @framebox/email-capture`, or ask an agent ("add the framebox email capture").

## Add a component

1. Put the file in `registry/framebox/<name>/<name>.tsx`. Import shadcn primitives from `@/components/ui/...`.
2. Add an item to `registry.json` (name, type, title, description, `registryDependencies`, `files`).
3. Run `npx shadcn@latest build` and commit `public/r` with it. The served files are the built JSON.

## Items

- `email-capture`: waitlist or newsletter signup that posts `{ email }` to an endpoint.
- `testimonial-card`: quote card with avatar, name, role and optional stars.
