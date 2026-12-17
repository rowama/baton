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

To open one from GitHub, choose **GitHub repository** ([how](user.explore-a-recipe#github)).

**Open recipe** on a map lets you choose a different one. **Cancel** takes you back to the map you had, as you left it. If the other recipe cannot be opened, the page says why and your map is still there.

## Open a recipe from GitHub {#github}

Choose **GitHub repository**, paste the link from your browser and choose **Find recipes**. You can paste a link to:

- a repository, such as `https://github.com/owner/repository`;
- a recipe's folder in it, on any branch or tag;
- a recipe's `recipe.yaml`.

If there is one recipe, it opens. If there are several, choose one; each is listed with its version and folder.

The map says which repository, folder and version of the repository you are looking at. Everything you read comes from that one version, even if somebody changes the recipe meanwhile. To see the newer one, paste the link again. A bookmark of the map leads back to the same version.

Baton keeps a private copy while the page is open and removes it when the page closes. Opening a recipe does not install it or say that it is safe to run.

**A private repository** opens if this computer is already signed in to GitHub with an account that can read it. To sign in, use GitHub's own command-line tool in a terminal:

```
gh auth login
```

**If it does not open**, the page says why under the link, and you can correct it there:

- *GitHub does not show it to this computer*: the name is mistyped, or the repository is private and this computer is not signed in to the right account. GitHub does not say which.
- *No branch or tag called that*: it was renamed or removed. Paste a link to the repository itself.
- *No Baton recipe was found*: a recipe is a folder with a `recipe.yaml` in Baton's form.
- *GitHub could not be reached*: check your connection. The recipes on this computer still open.

## Read the map {#map}

Above the map are the recipe's purpose and three short lists:

- **What you give**: what it needs from you at the start.
- **Where you decide**: each question it will ask you, and when. Choose one to find it on the map.
- **What you get**: the files it leaves in your project.

A recipe that limits how often work is sent back for correction has a fourth list, **When work goes back**. Each entry says what is counted and how many are allowed ("At most 3 rounds of review for each draft of Write the package"), which check sends the work back and to which part, what runs again, and the choices you will have when the limit is reached: stop, allow more rounds, accept the work despite a check with your reason, or give new instructions. A check marked *only when that check runs* is skipped at some sizes or answers. Choose a check to find it on the map. `baton plan <recipe>` lists the same rules under **Corrections**.

Each box on the map is a part of the process.

- A solid arrow means *then*: the part it points to comes next. Parts side by side do not wait for each other.
- A dashed box runs only sometimes. The box says when.
- Where the process splits into separate routes, each route has its own column, headed by when it is taken.
- A box marked with a number of steps is a group. Choose it to see the steps inside, and choose it again to close it. A dotted arrow shows where a group goes back to when its work needs another round.

Point at any line to see what it means. Any word with a dotted underline explains itself too: point at it, tap it, or move to it with the Tab key.

**Whole map** closes everything and returns to the start. The page's address remembers what you opened, so you can bookmark it.

The wording comes from the recipe itself: its own titles, and what it declares about each part.

## Look at one part {#details}

Choose a box to open its details beside the map. They say:

- when it runs, and what it comes after;
- who does it: an AI helper, a program that comes with the recipe, or a person, and whether it may change your project's files;
- what it reads, and which part each thing comes from;
- what it hands on, and who uses it;
- its checks, and what you are asked to decide.

A check marked *The program's verdict on …* is binding. It names the work the program checks. If the program reports a problem, the parts that depend on it don't run until the work is corrected. It also says whether you can make an exception, and who settles anything the program could not decide.

While a part is chosen, dashed arrows show where output flows: into it from the parts it reads, and from it to the parts that use its own. Point at one to see what it carries. To hide these arrows, clear **output flows to** in the key above the map; Baton remembers your choice.

Each part has its own names for the things it reads, such as *design* or *profile*. Point at a name to see what it stands for and what is in it. Choose an underlined link to go to the part it names.

**Its files** lists the instructions, forms and checklists the part uses. Choose one to read it, then **Back to** returns you to the part. Files are shown as plain text and never run. **Exactly as declared** shows the recipe's own lines.

Something marked *known once the work starts* or *from your project* is not in the recipe: you, or the project, supply it when the work runs. *From Baton* marks what Baton itself supplies.

Press Esc or **Close** to put the details away.

## Show one route {#ratings}

Many recipes rate the work first, such as by size, and do more or less because of it. Point at a rating's name to see what it means in this recipe. In the recipe builder, for example, *Software* is about small programs written to do steps of your process automatically, not software you already use.

Under **Show what runs when**, choose a rating. Parts that would not run are faded and marked *does not run*. A part that depends on a rating you have not chosen yet, or on an answer you give later, stays on the map with its condition.

Ratings the recipe does not allow together are marked *not with this*.

## Read everything {#everything}

Below the map, **Everything else in this recipe** holds its settings, as the recipe's own lines, and every file.

## A recipe with problems {#problems}

If a recipe has something wrong with it, such as a missing file, the map still opens when the steps can be read. A notice lists each problem, and says that Baton would not run the recipe as it is. Ask whoever made it for a corrected version.

If the steps cannot be read at all, nothing opens and the page says why. The most common reason is a recipe written for a newer Baton. See [installing and versions](admin.install-and-versions#here-now).
