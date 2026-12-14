---
id: user.explore-a-recipe
title: Explore a recipe
audience: owner
order: 42
summary: See what a process does, where you decide and what you get, as a map you can open one part at a time, before you use it.
related: [user.start-with-a-goal, user.new-versions-of-a-process, recipes.recipe-builder, admin.recipes-and-vendoring]
---

## Here, now {#here-now}

A **recipe** is a process Baton can run. To see what one does, open the setup page and choose **Recipes**:

```baton
baton ui
```

Choose a recipe from the list. Its map opens. Opening a recipe only reads it: nothing runs, nothing is installed, and your project stays as it is.

## Choose what to open {#open}

**Baton's catalog** lists the recipes that came with Baton. It works without a network.

To also see the copies one of your projects uses, choose the project under **Also list the recipes used by**. A project keeps the version it started with, so you may see an older version there beside a newer one in the catalog. The list says where each one comes from. A project is offered once you have run `baton ui` in its folder.

**Open recipe** on a map lets you choose a different one. **Cancel** takes you back to the map you had, as you left it. If the other recipe cannot be opened, the page says why and your map is still there.

## Read the map {#map}

Above the map are the recipe's purpose and three short lists:

- **What you give**: what it needs from you at the start.
- **Where you decide**: each question it will ask you, and when. Choose one to find it on the map.
- **What you get**: the files it leaves in your project.

Each box on the map is a part of the process.

- A solid line means *runs after*. Parts side by side do not wait for each other.
- A dashed box runs only sometimes. The box says when.
- Where the process splits into separate routes, each route has its own column, headed by when it is taken.
- A box marked with a number of steps is a group. Choose it to see the steps inside, and choose it again to close it. A dotted line shows where a group goes back to when its work needs another round.

**Whole map** closes everything and returns to the start. The page's address remembers what you opened, so you can bookmark it.

The wording comes from the recipe itself: its own titles, and what it declares about each part.

## A recipe with problems {#problems}

If a recipe has something wrong with it, such as a missing file, the map still opens when the steps can be read. A notice lists each problem, and says that Baton would not run the recipe as it is. Ask whoever made it for a corrected version.

If the steps cannot be read at all, nothing opens and the page says why. The most common reason is a recipe written for a newer Baton. See [installing and versions](admin.install-and-versions#here-now).
