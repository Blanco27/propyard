# propyard

Installs [Propyard](https://github.com/Blanco27/propyard), the Claude Code plugin that builds whole sets of 3D assets in Blender.

```bash
npx propyard          # install
npx propyard update
npx propyard remove
```

It looks for Claude Code, Python and Blender, asks before it changes anything, and then runs the `claude plugin` commands for you. Add `--yes` to skip the question.
