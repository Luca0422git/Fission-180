# Configurations (gap G-66, the CONFIGURE panel)

Branch `parity/configurations`, 2026-12-22.

## Next

1. [ ] Table with parameters and switching (`configurations_core.py`, `configurations.py`, `configurations_ui.py`)
2. [ ] Suppressed features
3. [ ] Material, appearance, visibility
4. [ ] Insert with a chosen configuration, Switch Configuration
5. [ ] Export of a chosen configuration and of all of them; drawings
6. [ ] Custom theme tables

## How Fusion does it, and the plan

Autodesk's help site is blocked in the sandbox: this comes from web search summaries of the pages
named, not from reading them whole. What no summary said is under "not confirmed" below.

| Fusion | Source (help.autodesk.com, Fusion-Configurations) | Here |
|---|---|---|
| CONFIGURE panel: Configure turns the open design into a configured one and shows the table; Display Configuration Table opens it later | CFG-CREATE-CONVERT-CD, CFG-CONFIGURATIONS | Create Configured Design, Configuration Table |
| New rows are copies of the active one; Duplicate puts copies at the bottom; rename by slow double-click or right-click | CFG-ADD-CONFIGURATIONS | the same |
| The original configuration cannot be deleted or moved from the top row | CFG-ADD-CONFIGURATIONS; support article "Unable to delete the original configuration" | the same |
| A cell takes a value, name or expression; the design changes when the row is the active one | CFG-USER-PARAMETERS | the same |
| A configured parameter changed in Change Parameters changes the active configuration only | CFG-USER-PARAMETERS | the same, also for suppression, eyes, materials, appearances |
| Suppression: Suppress All, Unsuppress All, Invert on the column | CFG-SUPPRESSION | the same |
| Visibility: Show All, Hide All, Invert; what is inside follows its parent | CFG-VISIBILITY | the same |
| Materials and appearances go into theme tables by themselves; the top table has one theme column with a drop-down | CFG-APPEARANCE, CFG-CONFIGURATIONS | the same |
| Custom theme tables: columns moved out of the top table into a child table | CFG-CUSTOMIZE, API ConfigurationCustomThemeTables.add | the same |
| Insert asks for the configuration (Select Configuration, with a search); right-click the component > Switch Configuration | CFG-DESIGN-INSERT | the same |
| Create Drawing picks the configuration; right-click a view > Switch Configuration (scope View Set or Drawing) | CFG-DRAWING | planned the same way |
| Export takes the active configuration; no built-in "all of them" was found | CFG-EXPORT-CD, forum | Export Configurations: any or all rows, a file each |
