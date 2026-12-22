# Changelog

All notable changes to JAOT are documented here.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) — Semantic Versioning.

<!--
  House style, so this file stays readable:

  - One entry per user-visible change, one to three lines. What changed and what it
    means for someone using JAOT — not how it was implemented.
  - Root causes, internal identifiers, file paths and function names belong in the
    commit message and in docs/ARCHITECTURE, which is where a reader who wants the
    mechanism should end up. `git log` is the detailed record; this is not.
  - No internal plan codes. If a reader cannot resolve a reference from this repo
    alone, it does not belong here.
  - One section per change type per version (Added, Changed, Deprecated, Removed,
    Fixed, Security), in that order. Never two "Fixed" blocks in one release.
  - Dates as YYYY-MM-DD, separated by a plain hyphen.
-->

> **Project history.** JAOT grew out of ~7.5 months of continuous development
> (first commit 2025-11-06, ~3,360 commits) before its public release —
> originally built as **Optera**, rebranded to JAOT on 2025-11-13. The
> entries below trace that history — from the early plugin-based prototype, to
> the universal SCIP rewrite, the marketplace, billing, the modular-monolith
> refactor, RAG, and the solver-agnostic, AI-assisted platform published here.
> Dates reflect when each change actually landed on the main line of
> development.

---

## [Unreleased]

### Changed
- **JAOS goes from 0.5.0 to 0.7.2.** The older version could give as optimal a point outside the bounds, or call a model with a solution infeasible.
- **A solve that names a model your organization does not have is refused with a 404.** It used to run and save a result tied to no model. A solve refused for the model it names no longer counts against the daily limit.
- **Everything that edits or solves an archived model answers 409.** Executing and previewing one answered 404. Comparing solvers on it, importing a data file, creating a trigger and solving with it as the source went through. A trigger that already exists keeps firing.
- **Comparing two runs marks a time in red only when the difference matters:** more than 10 % and more than one second.
- **The notice that a run has finished does not appear while that run is on screen.** It covered the button that closes the results.
- **Solving several objectives with the automatic solver says when Hexaly is not available and another one was used.** Solving one objective already did.

### Fixed
- **A database that stops answering no longer stops the whole API.** Requests that need it wait and get a 503 that says to retry. The health check answers within a second and reports the database as down.
- **The alerts on failed sign-ins and rate limits fire on a slow attack,** from 20 refused sign-ins or 300 answers with a 429 in ten minutes. They needed 10 and 20 per second.
- **A scan of the API is no longer reported as failed sign-ins.** Refused sign-ins raise a critical alert. Other requests without a valid session or key raise a low-priority one, with one mail for each scan.
- **A new instance starts without errors in its log.** Its API processes all filled the template catalogue at the same time, and all but one failed.
- **The alerts on API errors, slow pages, the AI provider and the contact form can fire.** They read metrics that were incomplete or did not exist: one API process out of four was counted, the workers were not read at all, and the first failure after a restart did not count. An instance that runs the monitoring stack needs the new `docker-compose.prod.yml` and `prometheus.yml` together.
- **The memory alerts do not count disk cache.** A container that reads a lot of disk raised them with most of its memory free.
- **An organization with a refused Anthropic key of its own no longer raises the alert about the platform's key.**
- **The formulas on the home page scroll with the keyboard.** On a narrow screen a long constraint scrolled sideways with a mouse or a finger only.

### Removed
- **The old visual builder.** `/builder` and every address below it now lead to the studio, and its API (`/api/v2/builder`) is gone. The documents saved with it stay in the database, their runs can still be opened, and the triggers already attached to one keep firing.
- **A new trigger takes a studio model only.** `model_project_id` and `model_project_version_id` are required, and the trigger list no longer filters by `document_id`.
- **The daily check of the Hexaly licence,** which ran where the licence cannot be read. The Hexaly worker reports the days left by itself.
- **Two unused columns of the users table**, `display_name` and `can_build_plugins`. Install 3.12.0 first and let it start: an older version still reads them. Take a backup before upgrading by hand (the deploy workflow takes one itself).

### Security
- **A model filed in a workspace is closed to the rest of the organization on every route.** Somebody who knew its id could still start an assistant conversation from it, have it or a change to it explained, compile against its datasets, create a trigger for it and solve in its name. All of them now ask for a role in the workspace of the model and answer 403 without it.
- **A trigger is filed in the workspace of its model.** It could be left in no workspace, where the whole organization could open it and read the results. Sending a different `workspace_id` is refused with a 422. The upgrade moves the triggers already saved and cannot be undone: take a backup before upgrading by hand (the deploy workflow takes one itself).
- **The secrets of the admin panel are encrypted in the database,** so a backup no longer holds the Anthropic key or the mail password in plain text. The first start encrypts the ones already saved. The key comes from the `JWT_SECRET` in your `.env`: keep a copy, because after it changes they have to be typed again, and the panel says which ones. 3.12.0 and older cannot read them, so follow section 3.5 of the disaster recovery guide before going back. Backups you already have are not changed.
- **Resetting a secret in the admin panel no longer returns the one in your `.env`.** The answer to an administrator's request carried it in plain text.

## [3.12.0] - 2026-12-16

### Added
- **Leave or delete a workspace from its settings.** A member can leave, and the organization owner can delete it. Models, runs and triggers are kept for the people who could open them.
- **Transfer an organization to another member**, on My Profile. The new owner can create and delete workspaces; the old one stays as a member.
- **Notifications about your team.** The bell tells you when you are invited to a workspace, when somebody uses your invite, when your role changes, when you are removed, when a workspace is deleted and when an organization becomes yours.
- **A new dataset starts from the model's own values**, instead of an example for some other model. The editor warns about a set or a param that is empty.
- **Refusal fallback for the AI assistant.** When Sonnet 5.5 or Opus 5.5 declines a request, Anthropic answers it with another model inside the same call, so a harmless request that is declined by mistake still gets an answer.
- **Filter, search and sort the run lists.** The executions list and a trigger's run history can be filtered by solver, searched by run id or model name, and sorted by date, duration or objective; runs with no duration or objective sort last. A trigger's history also shows the solver and objective of each run.
- **Solve analytics per solver.** A "By solver" tab shows each solver's runs, failures, success rate and average and median time, under its brand name. The status chart and the comparison table say verdicts in words ("Out of time") instead of raw codes.
- **Change your password and email address from My Profile.** Both need the current password. A new password signs out your other sessions; a new address takes effect when you open the link sent to it, and the old address is told about the change. Asking again cancels the link sent before.
- **Send the verification email again.** The banner for an unverified address has a button for it, so a lost email no longer leaves the account unverified for good.
- **Accounts an administrator creates get an invitation.** The person receives a link to choose a password (valid 7 days), and the users page can send it again. Before, such an account had no way to sign in.

### Changed
- **An invite link asks before you join.** It names the workspace, the organization and your role. Opening it used to join at once, and the page never said what you had joined.
- **An invite works while registration is closed.** A valid link creates the account inside the team that sent it. Sign-up for everybody else stays closed.
- **An owner transfers the organization before deleting their account** when other people use it. Before, the organization was left with no owner, and nobody in it could manage it.
- **"New model" adds a model to the list on the first save.** Every visit used to leave an "Untitled Model" behind.
- **The AI assistant says when trying again will not help.** With no credit, no key or a refused key it said "temporarily unavailable, try again in a moment". An administrator also reads what to check.
- **The cookie banner is a notice.** JAOT sets essential cookies only, so the banner says so and has one OK button. The accept-or-reject choice and the "Cookie Settings" link are gone, and the privacy policy no longer describes a cookie choice.
- **The AI assistant runs on Claude Sonnet 5.5 / Opus 5.5.** Sonnet 5.5 costs the same per token as Sonnet 5 and Opus 5.5 costs 20% less than Opus 5. A data-only migration moves existing installs and leaves a model you pinned on purpose alone.
- **The cost of Sonnet 5 is counted at its real price.** JAOT counted it at $3/$15 per million tokens; Anthropic kept the $2/$10 launch price. The monthly budget fills more slowly for installs that stay on Sonnet 5.
- **Public pages make no sign-in calls for visitors who are not signed in.** Each page view used to try three calls that failed and logged errors in the browser console.
- **Creating a user in the admin panel needs an email address.** It is where the invitation goes; a user created without one, or edited to have none, used to fail with a server error.

### Removed
- **"Can build plugins".** The admin panel stored and showed this permission and nothing used it. `can_build_plugins` leaves the API with it.
- **Plausible analytics.** The three Plausible containers, the tracking script on the public pages and the `PLAUSIBLE_*` settings are gone, and the privacy policy no longer names it. A production host now runs 24 containers instead of 27. An existing server keeps the old containers and volumes until you remove them by hand.
- **The onboarding emails.** New accounts no longer get the four welcome emails over their first two weeks; the first email an account gets is the one that verifies its address. Password resets, workspace invites and the notification emails you turn on yourself are unchanged. A migration drops the column that tracked the sequence, so take a backup before upgrading by hand (the deploy workflow takes one itself).

### Fixed
- **A few dozen visits at once could freeze the API, and take the site down with it.** A request held up to three database connections, and waited for a free one in a way that stopped the whole process. It now holds one, and a request with no connection free waits its turn before it starts. With 300 clients at once, every request is answered. A failing request was also run twice.
- **A crawler could crash the web server.** Each public page asked the API the same two questions, with no limit on the wait, so a slow API filled the server's memory with pages waiting. One answer now serves them all, and at most 100 pages are built at a time; the rest queue.
- **Counts of one read right.** "1 days ago", "1 filters active", "(1 attempts)" and 20 more messages now agree with their number, in the five languages.
- **Signing up from an invite opens the workspace you joined.** It ended in the studio.
- **The studio remembers the dataset you chose.** A dataset picked with "Use" used to last until the page reloaded, and the model then opened on "No dataset". The choice is now kept per model in your browser and put back when you open the model again, as long as the dataset still exists.
- **Solves made through MCP are recorded as MCP.** Every one was stored as an API solve, so the history's MCP filter found nothing. A project solve made with an API key is now recorded as an API solve instead of a visual-builder one.
- **A comparison explains a solver's refusal in your language.** Its rows printed the English message in every language; they now use the same translated text as the execution page.
- **An integer run's Sensitivity tab says why it is empty.** Shadow prices and reduced costs exist for linear models only; the tab now says so and points to the "What if things changed?" analysis, which works on integer models.
- **Production alerts about containers work on Docker 29.** A stopped solver worker, a container close to its memory limit and a restart loop raised no alert, because cAdvisor could no longer name the containers. A single restart now raises an alert too, and so does losing these metrics again. An upgrade needs `/run/containerd/containerd.sock` on the host, which Docker 29 installs.
- **A request the AI model declines is reported once.** The assistant now says the message was rejected. Before, a declined request looked like a cut-off answer and was sent again up to three more times, each one billed.

## [3.11.2] - 2026-10-27

### Changed
- **Sign-up links follow the registration setting.** When an instance takes no new accounts, the home page, the footer and the sign-in page offer "Sign in". Before, six buttons led to a form that said "Registration is currently closed".
- **"Write a Review" says up front when you cannot review yet.** A model page now says "Use this model in the studio before you review it" (or that you reviewed it already) in place of the button. Before, people filled in the whole form and learned it only on submit.

### Fixed
- **On a phone, the public header had no menu.** At 390 px wide it hid Marketplace and Docs and showed no button, so a visitor reached them only through the footer. A menu button now holds both links.
- **Confirm buttons say what they do.** Removing a member, deleting an API key, a trigger, a schedule, an organization or a review asked "Are you sure?" over a button that said "Accept". The button now says "Remove" or "Delete".
- **Archiving a model shows an archive icon.** The row's button showed a trash can, which reads as "delete forever". Archiving can be undone from the toast and from the Archived view.
- **The API keys page tells keys apart and lists only live ones.** A new key shows its last four characters (`ok_live_…a1b2`). Keys made earlier show the prefix alone. Revoked keys leave the list.
- **"Commit…" is off when nothing changed since the last version.** Its tooltip names the version the model already matches. Before, the dialog opened and the commit did nothing.

### Security
- **An email signup no longer makes a hidden API key.** Every new account got a live "Default API Key" that was never shown anywhere. Keys are now made on the API keys page, where the value is shown once. Keys that exist already are kept.
- **The home deploy runs cloudflared 2026.10.3.** Older versions trust eight eMudhra intermediate certificates whose private keys are weak, so someone with those keys could pose as any site.
- **The web app runs Next.js 16.4.3.** 16.3.6 had a critical advisory for self-hosted sites: a crafted request could poison cached pages for other users, and image optimization could be made to fetch other addresses.

## [3.11.1] - 2026-09-25

### Fixed
- **A fresh install of 3.11.0 could not start.** SQLAlchemy 2.1 came out the same day and changed its default PostgreSQL driver to one JAOT does not ship. JAOT now stays on SQLAlchemy 2.0. Version 3.11.0 was never deployed.

## [3.11.0] - 2026-09-25

### Added
- **JAOS is a fifth solver.** JAOS is an open-source LP/MIP solver (Apache-2.0). It gives the same answer and does the same work on any machine and thread count. Pick it by name, or add it as a column in a solver comparison. Automatic selection never picks it.
- **JAOS shows its progress while it solves**, as SCIP does: the best plan, the bound and the gap, live. A comparison draws its trace next to the other solvers'.
- **JAOS reports shadow prices and reduced costs for a linear model**, and takes a warm start from an earlier run. A partial start is completed. The run says whether JAOS used it.
- **"Run now" on the trigger page** runs a trigger once with its own settings. It uses your session, not the trigger secret.
- **An Edit form on the trigger page** changes the name, the solver the trigger runs on, and the defaults of its override fields.

### Changed
- **`auto` can fall back to JAOS, as it can to CBC and GLPK.** When the solver its rule prefers is not installed, it now tries SCIP, HiGHS, CBC, JAOS, then GLPK. It still never picks JAOS, CBC or GLPK first.
- **The solver race on the home page runs all five solvers.** JAOS ran out of time on the burn-in plan, like GLPK. It found no plan in 60 seconds. Its bound says no plan uses fewer than 17 chambers. When two solvers run out of time, the note under the chart now names both and no longer shows only the first one's bound.

### Fixed
- **The Hexaly runbooks named a container that does not exist**, so their `docker logs` and `docker exec` commands failed. They now use `jaot_prod_celery_hexaly`.
- **The Solve panel kept its last live figures after the run ended.** SCIP proved 485 optimal and the panel still said 450 with a 7.78% gap. It now shows what the run returned.
- **A run stopped by its time limit with a plan said "Finished without a solution"**, and its results drawer showed no objective, no variables and no link. It now says "Stopped at the time limit with a plan" and shows the best value found. This affected every solver.
- **The Solve panel counted every progress point as an incumbent, and its "Elapsed" stopped at the last point.** It now counts changes of the best objective, and the clock keeps running.
- **"Runs of this model" stayed one run behind** until the page was reloaded.
- **The execution page assumed an optimal answer.** It said "why this is optimal" and "binding at the optimum" on a run stopped by its time limit, and printed the raw code `time_limit`.
- **The comparer's gap chart could stretch its axis to 3,000,000,000,000%.** A solver whose first answer is 0 has no relative gap, and one such point flattened every line.
- **The comparer's agreement note said "the solvers reached the same objective"** under rows that ran out of time on other values. It now names the solvers it compared. The gap chart's legend shows brand names.
- **GLPK called an infeasible linear model an error, and refused a model with bounds and no constraints.**
- **Marketplace "Executions" and "Success Rate" never counted runs from the studio**, so a model its users had run still showed 0 and a dash.
- **Four review messages were English in every language**, among them "use this model in the studio before reviewing". The review report button said "Submit Review"; it now says "Report".
- **On a phone, the solver comparer and the execution page scrolled sideways**: the page grew to the width of their tables.
- **Signing up showed a disabled button and no reason** until the terms box was ticked. The button now works, and the form says what is missing.
- **Admin settings showed raw key names as group headings**, such as "AUTH MAX" and "APP VERSION".
- **An empty AI provider account never triggered the admin alert** that says to top it up: Anthropic's real reply was not recognised.
- **Twelve industry guides in the docs showed a broken image.** They linked builder screenshots that were never added.
- **The studio's solver matrix, the model's runs and scenarios, the comparer (checkboxes, table, chart axes and notes), the home page race and the admin System tab printed "HIGHS" or the raw key.** They now print the brand names.
- **JAOS was nearly invisible in the comparer's and the matrix's line charts on the dark theme**, and GLPK on the light one: charts took the colour palette by position. Each solver now has its own colour in every chart, readable in both themes.
- **The API docs for the solver comparison left JAOS out of every example**, and several pages counted four solvers.
- **The comparer's work chart and the home page race said "1 nodes"**. The words follow the count now, in every language.
- **A trigger ignored the defaults of its override fields.** A field `solver` with the default `jaos` still ran on SCIP when a call left it out. Defaults now apply, and a required field with a default no longer has to be sent.
- **Trigger runs lost the model they ran.** The executions list called the model "External" and the execution page said no model was behind the run. Trigger runs now link to the pinned model and version.
- **The execution page said "triggered externally" for every run with no saved model**, Custom Solve included. It now says where the run came from: a trigger, Custom Solve, the API, MCP or a solver comparison. The executions list says "No saved model" instead of "External".
- **Solves sent with an API key and no origin were recorded as "Manual"**, like Custom Solve in the app. They are now recorded as "API".
- **A trigger fired with an unknown solver answered 202** and failed later, leaving a run on a solver that does not exist. It now answers 422 at once, and records the refused call.
- **Trigger refusals were English in every language.** Unknown or missing override fields and an unknown solver now come with a code the page translates.
- **Run History offered Rerun on a run whose input was refused**, and each click added another refused run. It is no longer offered, and the server refuses such a rerun without recording a new run.
- **Run History showed "—" for a webhook that had already failed three times.** It now says how many attempts failed, whether another one is coming, and when the address was never called.
- **Every trigger page with no schedule logged an error in the browser.** No schedule is now a normal answer.
- **The enable and disable messages on the trigger pages were English in every language.** The "Required" column of the override schema also said "No" in English.
- **The refusal of a quadratic model by JAOS, HiGHS, CBC or GLPK was English in every language**, on the execution page and in Custom Solve. It is now translated. API clients still get the English message, and a new code beside it.
- **Weighted multi-objective mode asked for weights and then ignored them.** It refused to solve unless they summed to 1, and the server tried every weight anyway. The page no longer asks. The mode tries n weights spread from one objective to the other, with each objective scaled to its range.
- **A multi-objective front could hold a point that another point beat.** With max 3x+5y against min 2x+4y, weighted mode returned (10, 8) where (12, 8) was feasible. Each end of the front is now the best point for one objective and, among those, the best for the other.
- **Epsilon mode never reached the best value of the second objective.** The chart stopped at 10.6 where 8 was reachable. The front now includes it.
- **Multi-objective ran SCIP whatever solver was asked, and its page had no solver picker.** It now runs the chosen solver, or lets Auto pick one. A solver that cannot take a quadratic objective is refused before the run, with the reason.
- **A saved multi-objective run said "Optimal solution proven" over a row of dashes.** Its page now shows the front and says it is a multi-objective run. The history names it and says "Pareto front", and the multi-objective page links to it.
- **An objective that named an undeclared variable came back as an empty front.** It is now refused with a message that names the objective and the variable.
- **Custom Solve printed the API's English for a bad model**, such as `{'q'}` and `EXPR_PARSE_ERROR`. It now says what is wrong in the page's language, and so do the verdict and the solve time.
- **Custom Solve put a value next to the wrong variable's name**, and kept "Valid Problem" and the old answer on screen after the JSON changed.
- **Custom Solve drew every variable of a large model**: 2,897 zeros for a 3,000-variable model. It now lists the non-zero values, up to 200, and links to the saved run.
- **The execution history printed numbers in English format**, such as "6412.00" on a Spanish page.
- **Comparing two runs did not say which solver ran each one, its verdict or its objective**, and an unchanged objective was shown in red.
- **Breadcrumbs capitalised ids**, as in "Exe_1848fe…". "Back to Templates" on Custom Solve went to My Models.
- **An invited person with no account could never join the team.** Signing up opened a new organization, and the invite then refused it. The invite page now offers "Create an account", and that account joins the organization that sent the invite. An account of another organization is told to sign out and create one from the link.
- **Removing a member did not end their access.** They opened the same invite link again and were back in. An invite created before the removal no longer works for them. The remove dialog says so.
- **The shareable invite link was only a path**, on screen and on the clipboard. It is now a full address.
- **The workspace breadcrumb showed the workspace id** instead of its name.
- **Role names, the role-change message and two member refusals were English in every language.** The audit log's action names too.
- **Your own row in the member list offered a role menu and a remove button** that always failed. They are gone from your row and from the organization owner's.
- **"Display Name" changed only the profile page.** The member list, the public profile, the audit log and the data export kept the old name. There is now one name, and every page shows it.
- **Deleting your account with a wrong password showed nothing**, and the browser sent the request twice. The page now says the password is wrong.
- **The data export left out** your profile (bio, links), your workspaces, the invites you sent and the audit entries about you.
- **Joining a workspace was logged as "Member Invited".** It is now "Member Joined". API key creation and revocation, and invite revocation, are now in the audit log. The audit filter no longer offers "Credits Allocated".
- **A link invite you had just generated was missing from "Pending Invites"** until the dialog was reopened.
- **The copy-link, remove-member and revoke-invite buttons had no name** for screen readers.
- **Signing out put the page you were on into the login address**, so the next person to sign in on that browser landed on it.
- **"Create Key" with an empty name did nothing.** It now asks for a name.
- **"Health" in the studio's "Model at a glance" read "—" on every model**, while the Analyze tab showed its grade. It now shows the grade.
- **The Favorites page was titled "My Models"**, the name of the studio's model list. It is now "Favorites".
- **The old `/solve/<model>/publish` address opened the Build tab.** It now opens the studio's publish page.
- **A run that proved its model infeasible was announced as "completed successfully"**, in a green toast. The notification now says what the solver found (no feasible solution, unbounded, stopped at the time limit), with a warning toast. A run with no saved model is named after its problem instead of "Your model".
- **A member outside one workspace lost every run and comparison with no saved model from the history lists** as soon as any model was filed in that workspace. Custom Solve runs are back in their list.
- **A deactivated account could still sign in.** The login answered with a session and a refresh token, and every page after it sent the person back to the login page with no reason. An admin's "Delete" deactivates too. Signing in now says the account is disabled, and no session is created.
- **"What I Publish" cut off the model name and the actions at desktop width**, when a listing had a long description.
- **The Pareto chart printed its method as "Weighted" in every language**, and the Spanish page titled it "Pareto Front" and "Epsilon Constraint".
- **The execution page's solve summary wrote the gap and the time in English format** ("0.00%", "0.00s") on every page, and the Spanish solution explorer said "Binding".
- **The unread count on the notification bell and the coloured toasts failed the WCAG AA contrast check** (the bell white on light red 3.8:1, the green "Execution completed" 4.25:1, the orange warning about 3.1:1).
- **Switching from another language back to English did nothing.** The page stayed in the other language. It now loads the English page.
- **Opening "New dataset" right after saving one gave a dialog whose buttons could not be clicked.** The closing dialog's overlay stayed on top of the new one.
- **A scenario that failed to launch said why in English in every language.** Its code sat inside the error detail, where the web client did not look.
- **The language button's name was only "EN" for screen readers, and "Sign In" in the public header was a button inside a link.** The button is now named "Language: English", and each header action is one link.
- **The switches on the admin settings page had no name for screen readers.** Each control is now named after its setting.
- **The maintenance notice was on the page twice, and `/maintenance` said "Under Maintenance" while the site was up.** The notice now shows once, and a visitor who opens `/maintenance` on a working site goes to the home page.
- **The author of a listing was invited to "Be the first to review this model!"**, under a line saying they cannot review it. The author now reads "No reviews yet."
- **An infeasible run had a green "Completed" badge on its page and in the run history.** The badge still says "Completed", and it is grey when the solver found no plan.
- **Long formulas in the JModel math view were cut off at the right edge.** They now wrap after a plus sign or a relation.
- **Admin → Users → "Delete" said "This action cannot be undone", but it only deactivates the account.** The action is now "Deactivate", and its dialog says an admin can turn the account back on with Edit.
- **The "Get set up as an author" checklist did not change after Withdraw or "Publish again"** on the same page. It now loads its steps again.
- **Restoring a version over unsaved changes sent a request that failed before the studio asked.** The studio now asks first.
- **With registration closed, the sign-up page named `support@jaot.io`**, which is wrong on a self-hosted instance. It now links to the site's contact page.
- **The admin executions list showed "—" as the model of most runs, and did not say which solver ran.** A run with no saved model is now named after its problem, and a new Solver column and filter show the solver.
- **JModel errors about a dataset were English in every language**, such as "model grounds to zero variables". Fourteen more compile errors now come with a code, and the editor translates them.
- **A JModel compile error said where it was as a character count**, such as "pos 712". The editor and the dataset import now say the line and the column.
- **"Last run" under the Solve button showed a cell of a solver matrix as the model's last run**, while "Runs of this model" did not list matrix runs. Both now show only the model's own runs.
- **The marketplace publish form accepted a tag of any length**, such as one of 60 characters. A listing now has at most 10 tags of at most 30 characters each, and the form says so. Blank and repeated tags are dropped.

## [3.10.0] - 2026-09-24

### Added
- **A solver comparison shows how much searching each solver did, not only how long it took.** One small panel per solver: the nodes it explored, or the simplex iterations on a model with no tree, against the clock. The time chart says who was slower, and there are only two reasons — the loser explored far more of the tree, or each node cost it more. On a 220-item knapsack GLPK covered thirty-seven times more tree than SCIP, at twenty-eight times the rate; nothing on the page said so before. Every panel keeps its own vertical scale, because a node in one solver is not a node in another; the clock is the part they share, and a solver that reported only its final count gets a single dot rather than a curve.

### Removed
- **The last billing data is deleted from the database:** 9 tables (credit transactions, invoices, withdrawals and others) and 13 columns on organizations, runs and trigger runs. Billing left the product in v3.0.0. The deploy keeps a backup taken just before.

### Fixed
- **The author link on a marketplace card dropped the page language**, so a Spanish reader landed on the English author page after a redirect.
- **HiGHS left the constant out of the objective.** For `3*x + 2*y + 100` it reported 2 where the other solvers reported 102. Automatic selection sends every linear model to HiGHS, so this was the default path.
- **HiGHS solved a different model when a constraint named a variable on both sides.** A share rule such as `x_a >= 0.3*(x_a + x_b)` was dropped from the solve, and the answer came back "optimal". It now counts as one coefficient in every solver.
- **Bounds on a yes/no variable were ignored by every solver.** A plant closed with an upper bound of 0 came back open.
- **SCIP said "infeasible" when it had only run out of time.** A hard model that found no solution before its time limit now reports the time limit and the bound it proved, like the other solvers.
- **HiGHS threw away the answer it held when the time limit hit.** It now returns that answer with its bound and gap.
- **HiGHS called an unbounded model infeasible.** It now checks once more and reports which one it is.
- **GLPK called an unbounded integer model an error.** It now says unbounded, like the other three solvers.
- **SCIP reported a gap of 10^20 on some runs**, and measured its gap differently from the other solvers. All four now use the same formula.
- **A coefficient written like `5e-05` made validation refuse the model**, so imported files with very small or very large numbers could not be solved.
- **Warm start ignored a run that stopped at its time limit**, which is the main reason to warm start. It now carries on from the answer that run held.
- **A run stopped by its time limit was labelled "Optimal value".** It now says "Best value found" and adds that the answer may not be optimal.
- **A two-objective solve could return an empty trade-off curve.** When the second objective had no worst value (for example emissions with no cap) and its best value was zero or negative, every point asked for better than the best, so none was found.
- **A constraint without a name could show the figures of the row before it.** Unnamed rows were numbered from 0 in some places and from 1 in others, so SCIP's "binding" marks and the reduced costs were read one row off. Every screen now calls them `c1`, `c2`, and so on.
- **Importing a file could produce a different model and solve it without a warning.** Two variables whose names differ only in punctuation (`x.1` and `x_1`) became one; the objective's constant was dropped; and a file with one quadratic row lost that row, the lower side of every two-sided row, and turned a coefficient of 0.00001 into -5. The first two are fixed. A file with rows JAOT cannot read is now refused and the message says how many and of what kind.
- **Triggered solves ran on the wrong worker, with the wrong solver, outside the limits.** A trigger's solve went to the small worker that sends email and webhooks, with no time limit, always on SCIP whatever solver the model chose, and without the instance's variable cap, time ceiling or daily quota. It now runs like any other solve.
- **Deleting a trigger left its schedule firing in the background forever.** The leftover entry is now removed on delete, and on its next tick for triggers deleted earlier.
- **A schedule whose model failed on every run never switched itself off.** Only a failure to queue the run was counted; a failed solve reset the count to zero.
- **The minimum time between scheduled runs could be bypassed** depending on the minute the schedule was saved: `*/5 9 * * *` saved at 09:52 was accepted and then ran every five minutes each morning.
- **Restoring an older version could throw away JModel text without asking**, and committing that text could report success without saving it, whenever the text did not change the compiled model (text that does not compile yet, or a comment). Both now treat the JModel source as part of the model.
- **Requests that arrived at the same moment could all pass a limit that had room for only some of them**, so the daily solve quota could be overrun and a comparison's all-or-nothing quota check did not hold. The check and the count are now one step.
- **The owner of an organization could not save its profile page**, which answered "Only admins can update organization profile" to everyone except the operator of the instance. Its "public profile" box also always loaded unchecked, so saving the page switched the listing off.
- **In the visual builder, a change to a coefficient alone did not make a new checkpoint**, so restoring an older version afterwards lost that change with no copy of it.
- **Two commits at the same moment could create a duplicate version** and count versions wrongly.
- **Copying a JModel-written model from the marketplace dropped its JModel source**, so the copy could not be run on your own data.
- **Copying a marketplace model by its short name (`knapsack`) made a copy that lost its link to the listing.** It could not take new input, did not count as an adoption, and could not be reviewed.
- **A model's star rating could stay wrong after moderation.** Deleting a review as an admin left its stars in the average, and hiding or showing a review did not change the average at all. Two reviews written at the same moment could also overwrite each other's effect.
- **The admin author leaderboard gave one review as much weight as fifty**, and counted withdrawn models. It now averages the reviews themselves, like the public author page.
- **A withdrawn model still showed its reviews and still accepted new ones.**
- **The backup script stayed silent when the database dump failed**, and left the broken half-written file as the newest backup. It now sends the failure email and keeps only verified dumps.
- **The restore script could not restore an encrypted backup**, did nothing at all on an install without offsite storage, and could run a restore while the application was still writing to the database. All three are fixed.
- **Forum sign-in failed for some users** with "Bad signature", when the signed data contained a character the address bar changes (a `~` in the name was enough).
- **A contact-form message from an address with accents was lost without a trace.** An address such as `josé@ejemplo.es` stopped the delivery before it started, and the message stayed pending with no error and no alert.
- **A secret set in `.env` was shown as configured but never used.** The admin panel said "Configured (env)" for an Anthropic key, an SMTP password or storage keys in `.env`, and the error message suggested putting them there, but the app read them from the database only. A value set in the admin panel still takes priority.
- **Cancelling a CBC or GLPK solve left the solver program running** on the server until its own time limit, up to an hour, slowing down the next solve on that worker. It now stops with the solve.
- **One comparison that hung or crashed could block every comparison on the platform, and stay "running" for good.** A comparison now has a time limit covering all its solvers, a solver that crashes its worker is recorded as failed instead of being run again and again, and a comparison whose worker died is closed. A matrix row cancelled while it was still being prepared now shows its solvers as cancelled, not as failed.
- **A solve waiting behind a long one could be marked "failed, lost task" and then run anyway, with its result thrown away.** A waiting solve is now left alone while its queue still has work in it, a solve that was already stopped is not run, and the status page reports the stop instead of "pending". The page that waits for a result also stops at once when the solve was cancelled, instead of after ten minutes.
- **Opening another comparison while one was running could switch the screen back to the old one**, because a late answer for the old one overwrote the new one. Answers for a comparison you are no longer looking at are now ignored.
- **The API keys page said you had no keys when the list failed to load.** It now says the list could not be loaded and offers a retry.
- **Leaving a model in the studio within a second of an edit lost that edit.** The save waiting to go out was cancelled when the page changed, and nothing warned about it. It is now sent on the way out.
- **The assistant said "Something went wrong on our side" when the monthly AI budget was spent or when a message was refused by the content filter.** It now says which one, so users stop retrying. In the studio, a second failure with the same cause also showed no message at all; every failure now shows.
- **The assistant received every new message twice**, once before the current model and once after it, and each copy was billed.
- **One empty reply broke the rest of a conversation.** A reply that spent its whole budget thinking was stored empty, and every later message in that chat then failed.
- **Large problems always failed on the advanced assistant model.** The step that splits a big problem into parts read the model's thinking as its answer.
- **AI spend on a reply that did not finish was not counted.** A failed retry, a reply that did not validate, or a user who pressed Stop or closed the tab was billed by Anthropic and missing from the budget.
- **Changing the AI budget took up to a minute to apply.** It now applies at once on the server that received the change.
- **The task worker logged two errors every day** for two scheduled jobs of the old billing layer that no longer exist. Their schedule entries are removed.
- **Numbers on screen followed the browser's language, not the page's.** A Spanish page on an English computer showed `1,234.5` in one place and `1.234,5` in another. All numbers now use the page's language.
- **Dates on the admin pages followed the browser's language instead of the page's**, and the analytics chart could label a day as the day before for admins west of Greenwich.
- **During a short server outage a running solve could be given up too early**, because the page sent several status checks at once and counted each failure. It now waits for one check to answer before it sends the next. The comparison and matrix pages do the same.
- **An upload, import or export after a long pause failed with the English words "Refresh failed"** and left the page signed in. It now ends the session and asks you to sign in again, like every other request. These requests also tell the server the page language now.
- **The admin AI dashboard counted hidden bookkeeping records as conversations, left out the cost of deleted conversations, and called every studio chat "accepted".** A conversation now counts as accepted when the model's draft was saved after the assistant proposed a formulation.
- **A contact-form message sent while the task queue was down was never delivered**, and the visitor saw an error although the message was saved. It is now kept and sent when the queue is back.
- **The assistant said "Something went wrong on our side" on every message about a very large model.** The model did not fit in the request. The assistant now says the model is too large for it, before anything is billed.
- **Two screenshots uploaded at the same moment could lose one of them.** Both uploads succeeded, but the listing kept only one, and the other file stayed in storage. Now one of them is refused when only one slot is left.
- **A lost solve could stay "pending" in the history for good while large solver-comparison matrices were waiting to run.** The clean-up job only looked at the 500 oldest open runs, and the waiting comparison columns filled that list.
- **Cancelling a run could say "cancelled" while the run was stored as completed.** A cancel that arrived as a model run was saving its result was overwritten, and cancelling a run that had already finished also answered "cancelled". The answer now matches what is stored.
- **Two `/solve` calls with the same `Idempotency-Key` at the same moment could solve the model twice.** The second one now waits for the first one's result.
- **"Remember me" ended after 7 days without a visit instead of 30.** Each token refresh gave the short lifetime. A deactivated account could also keep refreshing its session.
- **Asking for page 0 of the API keys, or a negative offset or limit on the builder and version lists, gave a server error.** It now gives a validation error that says what is wrong.
- **The general worker restarted every 30 minutes while any new user's onboarding email was waiting**, and the tasks it was running at that moment ran a second time. The emails for days 1, 3 and 14 waited inside the worker, which RabbitMQ does not allow past 30 minutes. They are now sent by an hourly job, and an account deleted or deactivated before the email is due no longer gets it.
- **Emails about a new review or an adopted model were always in English.** They now use the language the author chose, like the same notice on the web page.
- **Setting the JWT secret in the admin panel signed everyone out for good.** Sessions were signed with the new secret and checked against the old one, so even a fresh sign-in failed.

### Security
- **Frontend dependencies updated so `npm audit` reports nothing.** Tiptap 3.31.3 fixes an attribute injection in the rich text editor (GHSA-cp6q-959q-f8rh, GHSA-j95f-988m-3j2f), and the docs build no longer pulls a vulnerable TOML parser.
- **Next.js updated to 16.3.6.** Versions from 16.0 to 16.3.2 allowed remote code execution through the image optimizer (GHSA-2xp9-vwfh-vxw4).
- **A webhook could be sent to a service inside the server's network.** The address was checked, and then looked up a second time to connect, so a name that changed its answer between the two lookups passed the check. The webhook now goes to the address that was checked. Carrier-NAT addresses (also used by Tailscale) and multicast are now refused too.
- **One refresh token could be used twice at the same moment**, giving two valid sessions. A copied token could then be used next to the real one. Refresh now rotates in one database statement.
- **Anonymous calls through the MCP server skipped the per-address limit** that every other public request has. Each tool call now counts against the caller's own address.
- **Guessing a password in a fast burst got far more than five tries before the account locked**, because simultaneous failures overwrote each other's count. Every failed attempt now counts.
- **Workspace invites by email were never sent, and their secret link was written to the server log.** Anyone in the organization who could read the log could join with the invite's role. The link is now emailed and never logged, and only the invited address can accept it.
- **Forum sign-in trusted an email address JAOT had not verified**, so someone who signed up with another person's address could claim that person's forum account. The forum now checks such an address itself.
- **The monthly AI budget could be bypassed by deleting conversations.** The budget added up the cost stored on each message, so deleting a chat (or an account) took its cost off the month. Chatting and deleting could spend without limit. Deleted spend now keeps counting, with no link to the person.
- **Running a model through `/models/{id}/execute` (and the MCP tool built on it) skipped every solve limit.** The variable cap, the time ceiling, the daily quota and the rate limit now apply there too, and the time ceiling reaches the solver for models built from a card.
- **A deactivated organization kept solving through its triggers**, both on schedule and through the trigger secret. Triggers of a deactivated organization or user no longer fire.
- **Anyone who saw a trigger's URL could use up its daily budget with a wrong secret.** A wrong secret no longer counts against the trigger's limit.
- **Workspace walls had three gaps.** The model list named models filed in a workspace you are not in; anyone in the organization could change the logo, screenshots and description of a published model they could not open; and the live-progress connection sent the full solution of a walled run. All three now ask for the same workspace role as the model itself. An archived model also refuses changes to its public page.
- **The settings audit log kept every secret in plain text.** Rotating the Anthropic key, the SMTP password or the JWT secret stored the old and new value, and the Audit tab showed them. They are now masked, and an upgrade masks the entries already stored.
- **Anyone could block every password reset and email verification on the instance for a day.** The limit on those links was shared by all users, so a hundred junk requests used it up for everyone. Each link now has its own limit.

---

## [3.9.0] - 2026-09-01

### Added
- **A solver comparison shows how each solver closed its gap, not only where it ended up.** One line per solver on one clock, showing what was still left between the answer it held and the bound it had proved. A line that falls steeply found a good answer early; a line that runs flat spent its time proving one it already had; a line that reaches the bottom closed the gap completely. The scale is logarithmic because a real gap runs from 100% to a few ten-thousandths of a percent, and a linear one puts every decade below the first on the same pixel. SCIP and CBC report while they search, so they are drawn; GLPK reports without a clock and HiGHS reports nothing, so they are named under the chart instead of quietly missing from it.
- **The solver matrix says which solver to pick by default.** The grid tells you who won each dataset; a performance profile below it divides every solver's time by the best time on the same dataset and plots how often each one lands within a given factor of the winner. The curve at 1x is how often that solver was fastest, and where it flattens is the share of datasets it proved at all. Only a proven answer counts, so a run that hit the time limit holding a solution does not appear — otherwise the solver that gives up first would top the chart. It is drawn only from five datasets up: below that, one dataset changing hands moves a curve far enough to read as a difference between solvers.

### Fixed
- **The file AI agents read to discover JAOT undercounted the marketplace.** `llms.txt` said the catalogue spans 10 problem categories. It spans 34.
- **The MCP server told agents about three solvers.** JAOT ships four free ones (SCIP, HiGHS, CBC and GLPK) plus a profile-gated Hexaly, but the description an agent reads before choosing named only SCIP, HiGHS and Hexaly, so no agent had a reason to ask for CBC or GLPK by name.
- **A coefficient smaller than 0.0001 was read as two wrong terms.** Any figure a card wrote in exponent form, such as an expected return of 0.00005, reached the solver as a phantom variable plus a wrong constant. Where the model happened to use a variable named `e`, the two cancelled and that asset counted for exactly nothing, with no error anywhere.
- **Fourteen ways a model could quietly answer a different question.** A missing column, a row named with a space instead of a hyphen, a prerequisite with a typo, a plant that said it was closed, a stop added to a route table in a different order: each of these built a model that left out part of what the card asked, and every one of them still came back "optimal". They now say what is wrong and which row it is in. The affected cards cover knapsack, production, assignment, covering, procurement, network flow, routing, scheduling, portfolio and windowed tasking.
- **A card that could not be built answered with a server error.** Three of the five places that build a model from a card had no handler, so a mistake in the input looked like a fault on our side. All five now answer 422 and say what the generator refused.
- **The studio ignored every default value a card declares.** All 35 of them: 25 made the form refuse to submit over a number the card had already supplied, and the rest were dropped so the model ran on a hidden value instead of the advertised one.
- **A NaN or an infinity in the input reached the solver.** Both are accepted by JSON and survived every numeric conversion. They are now refused, naming the field.
- **Two API surfaces disagreed about which fields a card requires.** Ten cards called a field optional on one endpoint and required on the other.
- **A card whose settings had not been written since the last upgrade rendered without them.** It now refuses and says the catalogue needs reseeding, instead of building a different model.
- **A model you edited in the studio was thrown away when you solved it.** A model copied from the marketplace was always rebuilt from the original card, so any change you made to it by hand never reached the solver. Your version now wins everywhere. A copy nobody has edited is kept in step with the card instead, so the studio and the solve button stop disagreeing about what the model is.
- **Three cards reported the right total and an arbitrary plan.** Irrigation scheduling, renewable curtailment and reservoir operation each optimised a figure their own limits already fixed, so every schedule tied and one was picked at random. Each now weighs what actually separates one plan from another: evaporation and the electricity tariff by time of day, the compensation owed for each generator curtailed, and the value of water month by month. Reservoir operation also respects how much the outlet can pass in one month.

### Changed
- **The marketplace list no longer fetches four large fields it never shows**, and counts rows without reading them.
- **Two card types refused an oversized input only after building the whole model.** They now check the size first.

### Added
- **A check that every setting a card declares is one its generator actually reads**, so a misspelt key cannot silently change the model.

---

## [3.8.0] - 2026-08-31

### Changed
- **The home page says what JAOT does in plain sentences, in all five languages.** The old copy leaned on slogans ("Don't just solve — understand", "AI Agents Meet Optimization", "Honest by design") and on six example results that were never measured ("23% distance reduction", "31% better allocation"). Every section now states what the product does and what the worked examples show; the six use cases describe the decision the model makes instead of quoting an invented saving. The "How it works" steps name the studio, JModel and the Data tab as they exist today, and the tool listing no longer carries a hard-coded count. The marketplace headings, the search-engine descriptions of the marketplace and the author index, and the contact confirmation follow the same style, and the Terms of Service describe the studio instead of a drag-and-drop builder that was retired months ago.
- **The studio and the results screens say things in plain sentences, in all five languages.** The in-app text used the same slogan style the home page shed: a dash standing in for a full stop, closing lines such as "one model, many scenarios" and "what you see is what was measured", and phrasing such as "derivative works are welcome, identical copies are not". Fifty-eight messages were rewritten as short sentences and re-translated into Spanish, Catalan, French and German. They cover the studio subtitles and hints, the JModel and dataset messages, the metric tooltips, the publishing help, the scenario and sensitivity notes, and the solver insights.
- **The rest of the in-app text follows the same plain style.** The glossary definitions, the builder messages, the trigger screens, the workspace role list, the settings, the maintenance banner and the legal pages had the same habit of a dash where a full stop belonged, plus a literal double hyphen that reached the screen as "--". 172 phrasings were corrected across the five languages, and the glossary no longer says a solution is "pressed against" a limit. Page titles keep their dash, which is what a browser tab expects.

### Fixed
- **Seventeen templates were solving with their settings thrown away.** A template card carries settings that tell its generator how to read the data — which column is the cost, which pairings are allowed, whether the goal is throughput or price. The marketplace copy of the card never stored them, and the marketplace copy is what the studio uses. Six of the seventeen failed outright when opened from the studio; the other eleven built a different model and still reported "optimal". A property portfolio ignored its risk ceiling, a warehouse layout could not price a slot at all, and a mine's haulage plan stopped maximising throughput. All seventeen now return the same answer through the studio as they do from the card.
- **Templates now answer the question their card asks.** A model can compile, solve and report "optimal" while reading none of the data it was given: the generator falls back to a hidden default cost of 1 or distance of 100, and every answer ties. Forty-one templates were doing that. All forty-one are repaired. Vehicle routing priced every leg the same, so any tour was optimal; cutting stock cut one of each piece; a portfolio's budget could never bind, so every asset was bought; a vessel that costs 15,000 a day to sail was free; every clinical trial phase lasted one month. A build check now changes each number in a card's example and rebuilds: a number that leaves the model untouched fails the build, unless the card names the field and says why it is context.
- **The train timetable and the tournament fixture list are real models.** Both sat on the shift-rostering generator. The timetable read no preferred departure, no journey time, no priority and no track headway, and the fixture list treated every team as an employee with an hourly cost of 1, so no two teams were ever guaranteed to meet. The timetable now chooses a departure minute per train, works each train's route out from the track segments between its stations, holds the stated headway on any segment two trains share, and shifts the trains where shifting costs least. The fixture list draws a single round robin, picks who hosts each game, keeps every club near half its games at home, and caps how many away games a club plays in a row.
- **The job shop schedules operations instead of staffing shifts.** Its card promised a makespan and a fixed processing order and delivered a shift roster with no durations and no precedence. It now places eleven operations from four orders on three machines, one operation at a time per machine, and finishes in the earliest hour the machine loads and the operation order allow.
- **The studio form sends the whole example.** The form is built from a separate list of fields, and that list had fallen behind the example data on twenty-five cards. Any value with no field behind it was dropped between "Load example" and "Solve". Of the eight cards affected, four then failed outright and four came back "optimal" with a different answer — a mine plan returned 600,000 where its own example means 445,909. Adding a row had the same hole: a row the form builds carries only the columns it knows about, so four cards rejected it and six built a model on defaults.
- **Five cards described a model the platform does not run.** Satellite scheduling promised slew-time and downlink limits, dye batch scheduling promised colour-changeover costs and water usage, fleet dispatch promised truck payloads and cycle times, and the train timetable claimed to read a speed class. None of those exist in the models. Six more cards counted things their data does not have — four fields where there are two, forty students where there are six, a warehouse capacity four times the real one.
- **Every card states the true size of its model.** The variable and constraint counts are served by the API and fed to the assistant, and fifty-five of a hundred and two were wrong. One said 24 variables for a model that builds 1,250.
- **One template had no text in any language but English.** The marketplace and the studio read card text from the translation files, and fall back to English without saying so when a card is missing. The check meant to catch that counted the translation file against a hardcoded number and never looked at the templates, so it stayed green.
- **A train timetable ignored a one-minute safety gap.** A corridor that asks for one minute between trains on a shared track got no gap at all, so two trains could enter the same section in the same minute. Anything above a minute always worked.
- **The frontend's copy of the API contract can no longer fall behind the API.** It is generated from the backend and committed, and nothing checked it: the only thing that refreshed it was a local build step that quietly did nothing when the server was not running, and quietly wrote *old* types when an out-of-date server was. A build check now regenerates it from the code and fails if the two disagree.
- **The sitemap lists the marketplace again.** It was built during the Docker image build, where the API is not reachable, so the fetch failed, the error was swallowed and the file was baked with only the home, the legal pages and the documentation — 78 addresses, with all 103 model pages and every author page missing. It had been that way for as long as the sitemap has existed, and it looked correct on a developer's machine because that one builds the page fresh on every request. It is now built when it is asked for.
- **Ten messages explained themselves only in English.** A Spanish, Catalan, French or German user who lacked permission read "You do not have permission to edit", while the English version named the role they hold and the role to ask for. The same gap dropped the reason behind a solver error and behind an invalid form. All four languages now carry the full message.
- **The import confirmation names the model again outside English.** In Spanish, Catalan, French and German it said only that the model had been imported; the English version has always named it.
- **An author's page carries the date of their newest model.** Every author entry in the sitemap said 1 January 2026, because the code read a field the server has never sent. A date that never moves tells a search engine nothing.

---

## [3.7.0] - 2026-08-26

### Added
- **A comparison now names any solver that still searched past the shared limit.** The row's Search time turns amber and a notice under the table says which solver and by how much, so extra time is never read as a fair loss.

### Changed
- **The documented numbers were re-counted against the code for this release.** The test figures were two releases out of date and still counted 30 financial endpoints, which ADR-008 removed; the import contracts were listed as five when there are seven; the Celery notes still routed a task module that no longer exists. The mutation-testing config was the worst of it: it targeted four deleted files and selected eleven test files that had all been deleted with billing, so a run picked up no tests at all and nothing could fail. Coverage is 87.0% measured, not the 79.7% the page claimed.
- **The README says where to try JAOT without installing it, and draws its architecture instead of typing it in box characters.** Both architecture diagrams are Mermaid now, so they render as pictures on GitHub.
- **Documented claims were re-counted against the code.** The MCP tool count, the number of containers a production host runs, the size of the search index behind the AI assistant, and the list of background task modules were all out of date. So was the description of the solver contract, which still named a method removed a phase ago.
- **A solver comparison stores the problem it compares once, not once per solver.** Every column of the table solves the same problem, and each was keeping its own copy of it: about 19 MB written for one row of four solvers on a model of 22,500 variables. The comparison keeps it, the columns read it from there, and comparisons already stored give their copies back — 59 MB of a 216 MB table on the development database.
- **The number of adoptions on a marketplace card is counted, not stored.** It was a counter bumped when somebody took a model and recomputed by nothing: it read 66 where the real answer was 6, and that was the figure a visitor saw. Every screen now counts the same way the author dashboard and the admin panel already did, so the three agree. It means "how many teams have this model" — an adopter who deletes their copy takes their adoption with them.
- **Every email JAOT sends now looks like JAOT.** They were built in a blue-and-grey palette that appears nowhere on the site, and the two a new account sees first — confirm your address, reset your password — had no template at all: plain Times New Roman on white. All of them now carry the same cream, brown and sage the platform does, with the wordmark in the same serif.
- **The monthly AI-spend figure is read once per minute, not once per caller.** Three places in the platform keep an expensive reading in memory for a few seconds so repeat callers do not pay for it again. Two of them let only one caller do the work; the third let every caller who arrived on an expired reading run the same database query at the same time. All three now use one shared piece of code, which makes each of them state out loud what a caller does while somebody else is refreshing.
- **FastAPI is on its current release again.** The dependency was held two years behind on 0.136, on the belief that anything newer dropped 228 of the API's routes. It did not: 0.137 changed how a mounted sub-router is stored, so the list the check was reading stopped being a count of routes. The API served every one of its 238 operations on the new version, and still does. Two tests that read that list now make a request instead, which is what they were trying to establish.
- **The frontend runs on Node 24.** It was on Node 20, which reached end of life on 2026-04-30 — so the image serving the site went four months without security patches, purely because nobody revisited the line since the first public commit. Nothing required Node 20: Next 16 asks for 20.9 or newer.

### Fixed
- **A re-run is recorded as a re-run.** Every one was stored as if somebody had pressed Fire, so the run history could not tell them apart.
- **A webhook refused because of its address no longer counts as an attempt**, and the notice names the trigger it belongs to.
- **A contact message with a form feed in it still reaches us.** The line-break fix removed carriage returns and newlines; Python treats five more control characters as line breaks in an email header, and any one of them still lost the message the same way.
- **A reply to a contact message goes to the person who wrote it, even if their name has a comma in it.** "Ann, Bob" turned one reply address into two, and hitting Reply sent to a name that is not an address.
- **A scheduled run that is still queued is no longer reported as failed.** The sweep that tidies abandoned runs judged them by age alone, so a run waiting behind a busy solve queue for half an hour was marked failed while it was about to start. It now asks the workers what they are holding first, and a run that was settled while the sweep was looking at it is left alone rather than overwritten.
- **A run abandoned an hour ago is not left waiting behind one that has been going for two days.** The sweep let long-running rows fill its whole batch, so the runs it exists to rescue were never reached — and it stopped logging at exactly that point.
- **A trigger no longer stops advertising a next run when you switch it off and on again.** The stored next run only moved forward on the ticks that fired or overlapped, so a trigger left off for a day came back showing a time that had already passed.
- **A webhook pointed at an address the server will not call says so, instead of blaming your endpoint.** The server refuses to call a private, loopback or link-local address, and that refusal was treated like a timeout: four tries over seven minutes, then a message saying the endpoint had not answered after four attempts — when nothing had been sent to it. It now says once which address it resolves to and what to do about it. A hostname that simply does not resolve is still retried, because it may come back.
- **A contact message with a line break in the name or the subject still reaches us.** Anything a visitor types goes into the reply address and the subject line of the email we receive. A line break in either made the send fail outright, and the failure was not one the retry path knew about: the message was dropped, its record stayed marked "queued", and no alert went out — so nobody knew it had been lost. Line breaks are now removed from every header, and the words around them are kept.
- **Re-running a trigger actually re-runs it.** The button reported success and returned a run number, and nothing happened: no solve, no entry in the run history, and the number named a run that was never saved. Every rerun since the feature shipped was lost this way.
- **A trigger fired at the same moment it was saved no longer disappears.** The solve was handed to a background worker a fraction of a second before the run was written down, so the worker could look for it, find nothing and stop. The run then stayed on "pending" for good, and because a scheduled trigger will not start while a previous run looks unfinished, one lost race could stop that schedule from ever firing again.
- **A schedule no longer stops firing because one run was abandoned.** If the worker handling a run was killed, that run stayed on "pending" with nobody left to finish it — and a schedule will not start a run while a previous one looks unfinished, so it went quiet for good while every tick logged an ordinary-looking skip. The sweep that already tidies abandoned solves now settles those runs too.
- **A scheduled run that is skipped still moves the next run forward.** When a tick was skipped because the previous run was still going, the schedule went on advertising a next run that had already passed.
- **A webhook announcing that a schedule was switched off is sent after it is switched off**, not before, so it can no longer report a change that the server then abandoned. It was also being lost entirely: the call that tells the scheduler about the change committed the transaction behind our back, so the webhook was queued against a commit that had already happened and then cancelled by the error handler.
- **Four links in the emails answered "page not found".** One was the unsubscribe line at the foot of every message, another was the whole "how is it going?" ask two weeks in. Both pointed at pages that never existed.
- **A notification email is sent in the background, and only recorded as sent if it was.** Author notifications — somebody adopted your model, somebody reviewed it — were never delivered at all: the code marked them sent and returned success without contacting the mail server. They are sent now, by a background worker, so a slow mail server never holds up what you were doing — and a failure leaves the record honest.
- **Opening a model in the studio no longer downloads every run it ever had.** The panel that re-attaches a running solve reads a status and a task id per run, and the server was reading each run's whole problem and whole solution to answer — about 11 MB at the top of the page size. The organisation page in the admin panel and the sweep that closes abandoned runs had the same shape.
- **Downloading your data takes under a second instead of twenty.** The export writes an id, a status and a date for each of your models and runs, and it was reading every run's whole problem and whole solution to do it — 128 MB read to write 252 KB, measured against an account with 1,253 runs. The file it produces is byte for byte the same.
- **A slow moment no longer throws you off your own dashboard.** The page checked who you were a second time and sent you to the login screen whenever that check failed, for any reason — including a rate limit you reach just by navigating quickly.
- **The workspace you are working in survives a network hiccup.** Any failed check discarded your choice and switched you to a different workspace without saying so, so the next model you created was filed in the wrong one. Only the server saying the workspace is gone or refused clears it now.
- **Anybody can read the home page, the marketplace and the docs without an account.** A visitor with no session, or one whose session had run out, was sent to the login screen from every page in the site, so nobody could find out what JAOT is without registering first. Only a page that needs a session redirects now, and signing in returns you to the page you asked for.
- **The deploy guide's log and troubleshooting commands name services that exist.** They told you to tail `celery_worker`, which production does not have — each solver runs its own worker — so anyone following the guide got an error instead of logs.
- **The domain boundary contracts are checked by CI.** They ran only as a pre-commit hook, which anyone can skip with `--no-verify`, while the README and the architecture overview both said the build enforced them.
- **An author's rating is the average of their reviews, not the average of their models' averages.** A model with one review counted as much as one with fifty, so a single five-star review on a new model pulled the whole author's headline up. The count printed under it ("from N reviews") also included reviews moderation had hidden, which the average left out — the sentence named a denominator that produced no part of the figure above it.
- **The JSON editor points at the mistake on every browser, not just the newest Chrome.** When a scenario's JSON does not parse, the toast says which line and column to look at. That reading only understood the wording V8 uses from Node 24 onwards, so on Firefox, on Safari, and on any Chrome about a year old it fell back to "the JSON is not valid" and said nothing useful.
- **The admin panel names every solver on the server, not one of them.** The System Information card read "SCIP (universal)", a fixed string written before the platform took a second solver. It now lists each solver with its version, and greys out one that is installed but not answering.
- **A paused schedule stops naming a next run, and a resumed one names the right next run.** The next-run time was worked out only when the cron expression or the timezone changed. So pausing left the old one in place, and a schedule paused on Monday and resumed on Friday advertised Tuesday — a time already past — until it next fired.
- **A trigger says which model it fires, by name.** The page showed the model's identifier and nothing else. To mark the scheduled ones the list also asked the schedule of every trigger one at a time, which cost one request per row and logged an error in the browser for each unscheduled one.
- **A new organisation needs a name, and a sane plugin ceiling.** The admin form took an empty name, a five-hundred-character one and a negative number, and wrote all three.
- **Losing access to a workspace closes the model at once, not on the next reload.** Somebody removed from a workspace kept a full workbench on screen — tabs, canvas, an enabled Solve button — while every request behind it was refused. The page now says the model belongs to a workspace you are no longer in, and that what you typed after that was not saved, the moment the first request is refused. It used to need a reload, so the two things still asking — the autosave and the poll that watches for a finished run — repeated a refused request every few seconds for as long as the tab stayed open. Both stop now.
- **The template gallery names its categories in your language.** Twenty-eight of the thirty-four read as machine identifiers — `advertising_media`, `cutting_packing`, `water_management` — in all five languages, including on the first card of the page.
- **The Usage Limits page describes the limits that exist.** It listed per-endpoint quotas that were never implemented, a sign-in limit off by three times, a password-reset endpoint under a name the API does not use, and caps under the setting names of the plan tiers removed a year ago. Every cap ships off; the page now says so, says what each limit counts, and names the setting that changes it.
- **Three endpoints the documentation named do not exist.** `POST /api/v2/import/preview` is under `/solve`, `GET /api/v2/dsl/status` went when JModel stopped being optional, and `POST /api/v2/auth/password-reset` is `forgot-password`. Every one of the seventy-seven routes the documentation names now answers.
- **The template gallery says how many categories there are.** It said eleven; there are thirty-four.
- **A listing's description sections have a ceiling.** A five-megabyte overview was accepted and stored, and every visitor to that model's page downloaded it.
- **Saving sections with the wrong field name is refused instead of quietly doing nothing.** It answered success and changed no text.
- **An instance that cannot store images says what that means for you.** Uploading a logo answered with the four settings an operator has to fill in, which the author of the model can do nothing about. Everything else about a listing works without images.
- **A logo upload that fails says so.** The message was "Uploading image...", the progress label. Removing a logo that failed said "Failed to save sections", which is a different action.
- **Archiving a model takes it off the marketplace.** A published model that its author archived stayed searchable, openable and copyable by anyone. Restoring the model does not publish it again: that stays the author's decision, one click, with the listing's history intact.
- **The Webhook column of a trigger's run history holds a value.** Every attempt and the final outcome are recorded now; nothing wrote them before, so the column always read "—", the admin panel's delivery rate was computed from nothing, and a result that never arrived was invisible. The person who owns the trigger is told when delivery finally fails.
- **Two clicks on the same invitation link no longer give an error.** The second one answered 500 with "Authentication service error"; it now says you are already a member.
- **The admin panel refuses an email address that is not one.** "not an email", an empty field and a 3000-character line were written straight into the account, and an address in capitals left a person unable to sign in. An address another account already uses now answers that it is taken, instead of an internal error.
- **The admin panel says why an edit failed.** An address already taken and "you cannot remove your own access" both read "operation failed".
- **A trigger with one run says "1 run".** The list printed the number twice: "1 1 runs".
- **The Team and Audit pages say why a member cannot use them.** They read "Select a workspace first", which implies there is one to select. Someone who belongs to no workspace, and who cannot create one because only the organisation owner may, found that out only after clicking through to the workspace list.
- **A rename the server rejects says why it was rejected.** The 422 carries the rule that was broken — how long a name may be — and the toast said only "Could not rename the model", so retrying the same length failed the same way.
- **The objective node writes a coefficient as a coefficient.** It read "1000google_ads + 800facebook_instagram + 500000tv_prime_time", with nothing between the number and the name, so each term looked like a single identifier.
- **Publishing to the marketplace is confirmed with a button that says "Publish".** It said "Accept" — the same word that closed the error dialog for a too-short description, so one word meant both "make this publicly visible" and "I have read that".
- **Restoring a version is a named button.** It was an icon with no text and no label for a screen reader, one per row, and every row looked the same.
- **A page in Spanish no longer prints the English word "unauthorized".** The run history put the API's own word between the filter row and the table.
- **One click on Create Account sends one request.** The client retried any server error up to three times on every request whatever the method, so a single click sent three POSTs. Nothing came of it against a closed instance, but a signup that timed out after the account was written would have been retried and answered "Email already registered" — telling a visitor their own address is taken. Only reads retry now.
- **An invite that cannot be accepted says so, however you arrived.** Following an invite link while signed out stashed the token, accepted it silently after login and swallowed the failure, so a revoked invite landed you on the studio with nothing said — while the same link opened while already signed in showed a proper "Invite not valid" page. Signing in now returns you to the invite, which reports what happened. The invalid-invite page also said the same thing twice, once generically and once from the server; it says it once.
- **The signup page says registration is closed before the form is filled in.** It found out by submitting: five fields, a button, and everything typed replaced by "Registration is currently closed". It asks on load.
- **A signed-in visitor who opens /signup is sent on, like /login already does.** The form rendered under the welcome wizard, and going through with it would have created a second account and organisation and swapped the session for it.
- **The footer credits all four solvers the platform ships.** It read "Powered by SCIP & HiGHS" on every public page while the studio offered SCIP, HiGHS, CBC and GLPK, and the page description beside it already named all four. These are licence-visible dependencies.
- **Switching language keeps the page you were reading.** The switcher passed the path and nothing else, so a comparison at `/solve/executions/compare?a=…&b=…` came back in the new language with no query string and a line telling you to add `?a={id}&b={id}` to the URL. The search and the hash now travel with the switch.
- **The Solution Explorer's four empty columns hold values.** Lower Bound and Upper Bound were dashes written into the page, and Binding and Slack always read "N/A" under a note blaming mixed-integer problems — shown on a run that was a plain LP with two continuous variables. All four now come from the range each variable was declared with: the bounds, whether the answer pushed the variable onto one, and how much room is left.
- **A custom solve says which solver ran, and shows the shadow prices it reported.** The response has always carried both. Under "Auto" the answer was the only record of where the routing landed, and it was not on screen; the sensitivity block was dropped entirely.
- **"Model at a glance" waits for the model instead of reporting zero.** It painted "Class —, Variables 0, Constraints 0" while the project loaded: four seconds on a 15-variable model, forty on a 22,650-variable one, all of it a number that was wrong.
- **The comparison page offers the run history instead of instructions for editing the URL.** Opening it with nothing chosen answered with a red error box reading "Two execution IDs are required. Add ?a={id}&b={id} to the URL." It now says to pick two runs and links to the history where they are ticked.
- **A refused sign-in explains the limit that refused it.** It answered "You have exceeded your daily rate limit of 300 requests", which is the wording for a caller spending their own API quota. The sign-in guard is neither: it counts attempts from one network address, so the budget is shared with everyone behind the same connection, and the 300 is a number no page shows — the organization row says 100,000 and the instance setting says 5,000. It now says what it counts, in the reader's language, and how long the wait is.
- **A run imported through the app is no longer described as triggered externally.** The page said "This execution was triggered externally" about a file imported two seconds earlier through the import page. It now says the run came from a file you imported and that there is no saved model to open or re-run.
- **The line under an AI explanation no longer claims data the run does not carry.** It read "Generated from your actual solution and sensitivity values" under an explanation that said, in its own words, that no sensitivity analysis was available. Only some solvers report them.
- **The analytics tiles add up to the total they sit under.** Completed + Failed + Timed Out came to 999 beneath a Total Executions of 1,002: cancelled runs counted toward the total and had no tile. Cancelled, Running and Pending now appear as soon as a run is in one.
- **An author page can reach every model it says the author published.** It listed fifty and stopped, with no pager and nothing saying more existed, while the header above reported the real total. The biggest author on the site publishes 102 models and 52 of them could not be opened from their own page — and that is the page a stranger is most likely to open. A "Show N more models" button now walks the rest.
- **"Average Rating 5.0" says what it is built on.** One listing out of 102 had ever been rated, and the headline beside "102 Models Published" read as a hundred models rated five. It now names the number of reviews behind it.
- **A visitor who is not signed in is offered sign-in before writing a review, not after.** The whole form used to open — five stars and two text fields — and accept everything typed into it; Submit then made no request at all and went straight to the login page, discarding the rating, the title and the review. The control now says "Sign in to review" and comes back to the model afterwards.
- **An author page is loaded once per visit.** Its load listed the translator among its dependencies, and it is used for one fallback message, so a render that handed back a new translator identity re-ran the whole load. Two requests for one page view, racing each other to set the list.
- **Reloading the workbench with an edit that has not been saved asks first.** Autosave waits 800 ms after you stop typing, and the JModel editor waits another 500 before that. A reload inside that window took the edit with nothing said: the editor came back empty and "Model at a glance" read 0 variables. The browser now asks before leaving.
- **An empty JModel editor says that the previous model is still the active one.** Deleting the source does not delete the model it produced — that is deliberate, so a stray select-all-delete cannot destroy a working model — but nothing said so. The editor read empty while "Model at a glance" went on reporting three variables and Solve stayed enabled.
- **"Model at a glance" explains a count of zero on a model that is waiting for its data.** A JModel source that declares `set I; var x{I}` has no variables until a dataset says what `I` is. The panel showed "Variables 0" beside two scenarios that had just solved that same model, which reads as a broken model.
- **The dataset check no longer promises more than it looked at.** It reported "Fills the model" after checking names, arity and shape, so a capacity of -999 passed with a green tick and then could not solve. It now says what it verified: every declaration has a value. Whether those values can be satisfied is what the infeasibility analysis answers.
- **The Solve tab no longer says your model has no formulation while it is still loading it.** For the first seconds of every load the solver matrix and the scenarios list showed an amber panel saying the model has no JModel source, with a link inviting you to go and write one, and then took it back once the model arrived. They wait for the model now.
- **The Search time in a comparison never exceeds the Time beside it.** The notice above the table says the difference between the two is what the solver spent building its model, and on sixteen stored rows that difference was a negative number — one of them by 1.9 seconds. Durations are now measured with a clock that cannot jump, both numbers round to whole milliseconds instead of one rounding and the other being cut, and the table caps the Search cell at the total and says by how much when it had to.
- **HiGHS reports the bound it proved on a model with no integer variables.** It read its bound and gap off counters that only a mixed-integer model has, so an LP it proved optimal showed a dash in both columns where the other solvers showed numbers, and the chart of how much room each solver had left dropped the HiGHS row and said underneath that HiGHS had reported no answer — one line below the row showing its answer. That line now says which of the two things is missing.
- **A comparison you stop keeps saying it was stopped.** The solve already inside a solver cannot be interrupted, so the run finishes it and then found every other column already cancelled — and wrote "Finished" over your stop. The label read Finished above a table three quarters of which said Stopped.
- **The solver comparison stops promising a wait it is not going to have.** With no solver ticked the page still said "up to 60 seconds", and clearing the time limit turned it into a zero-second run that the button happily submitted. The estimate now appears only when there is something to run, and a time limit under one second blocks the button and says why.
- **The marketplace tells search engines how many models it holds.** The page showed "All Models (107)" to a reader while the structured data next to it published a count of zero — a constant that could never be anything else. It now carries the real total, and says nothing at all rather than zero when the catalogue cannot be reached.
- **Counts of one read as one.** "8 solves, up to 1 minutes in total", "Run 1 solves?" and "1 runs" all came from strings with no plural form. The matrix estimate, its confirmation dialog and the favourites list now pick the right form in all five languages.
- **"Check your inbox" is no longer said when no mail is coming.** Asking for a password reset link a few times in a row hits a limit of three an hour, and the page went on showing the green "if this email is registered, you will receive a link shortly" over every refusal. Whether an address is registered still never leaks — an unknown address gets exactly the same neutral message — but a refusal that says nothing about the address now says so.
- **A session that has ended sends you to the login page.** Every screen used to answer for itself when a request came back unauthorized: the executions page said "No executions yet", which reads as "your work is gone" to somebody whose session had merely expired; the studio kept the whole logged-in shell up, with a Retry button that could only fail again. The app now notices once and says so on the login page.
- **A finished solve is no longer shown as happening in the future.** The Solve panel's clock was frozen at the moment the panel opened, so a run that finished afterwards read "Last run: solved · objective 7 · in 3 seconds", and the number never moved. It ticks now, and no past event is ever measured against a stale clock — the same guard the run history and the workspace header use.
- **A Pareto front now lists distinct trade-offs, and counts them.** Both scalarization modes solve the model once per weight or per epsilon, and several of those runs land on the same corner: a ten-point front came back as seven copies of the same point and three real ones, reported and drawn as ten trade-offs. Repeated points are now reported once, and a point another point beats outright — not a trade-off by definition — is dropped. The count follows what is on the chart. On the model that reported ten, four.
- **An upload the server cannot hold is refused at once, and says so.** A file goes into the server's temporary space twice — once as the upload arrives, once when the importer hands it to SCIP — so a file larger than half that space filled it. What that looked like: the browser uploaded for two minutes and then failed with a sentence about the server's disk. The size is now checked before the upload starts, and the refusal says how big the file is, how much this server can take, and to try a smaller model or gzip the file. The message is translated into all five languages.
- **CBC and GLPK now answer a model whose objective carries a constant.** Neither reads the file JAOT wrote for it when the objective has a bare number in it, and they disagreed about how to fail. GLPK refused the whole file, so every feasibility model — an objective of plain `0`, which is how you ask "does a solution exist at all" — died in milliseconds while the other solvers ran it, and a comparison lost that column. CBC read the same file, dropped the constant without a word, and reported an objective short by exactly that amount: `5 + 2x` came back as `2x`. The constant is now taken out of the file and added back to the answer and the bound, so all four solvers report the same number.
- **The JModel editor writes its most common compile errors in the page's language.** The box around the message was translated while the message inside it — the one line saying what is wrong and where — stayed English, so a reader who does not read English could never learn why their model would not compile. Sixteen messages now name themselves and are translated into all five languages: the syntax errors you hit while typing, a name that is not declared, a set with no members, a word of the language used as a name. The compiler's other messages still show their English text, and each one is a small change away from being translated too.
- **A run that does not exist says so in the page's language.** "Execution not found" was printed exactly as the server sends it — English — inside pages in the other four languages. The refusal now carries a name the page translates; the English text still travels for API clients.
- **A refused request names the field it is missing.** A model without an objective was rejected with the two bare words "Field required": which field went unsaid, and the words were English on a translated page. Solving a pasted model and importing a file both name the field now, in the reader's language.
- **An import that fails no longer answers with the solver's own words.** A corrupt MPS produced "SCIP failed to read file: SCIP: read error!", naming a solver the reader never chose and saying nothing they could act on. It now says the file could not be read as MPS and what to check. The library's text stays in the server log.
- **A link to a deleted model now says the model is gone.** It used to land you on the model list with nothing said, so the click read as one that had missed. Through the old `/solve/<id>/history` address it was worse: the workbench opened in full — tabs, solver picker and an enabled Solve button — over a model that no longer exists. The page now says so, and offers the way back and the run history, which outlives the model.
- **A comparison the daily limit cannot cover no longer spends part of it.** The quota was charged one solver at a time, so a comparison refused on its last solver had already taken the slots of the ones before it — and a matrix, which charges a slot per cell, could drain a whole day's quota on a table that never ran. The refusal now says how many solves are left as well as how many the comparison needs.
- **The admin lists can be paged past their first twenty rows.** The Previous and Next buttons never appeared on the users, organizations, models and API key pages, because each read a field the server does not send. An admin saw the first twenty rows of a hundred-odd and had nothing to click.
- **The admin model list can be searched.** The endpoint accepted a search term and ignored it, so a search that matched nothing came back with every listing in the catalogue. It filters on name and display name now, and the page has the search box the users and organizations pages already had.
- **Official and Featured are no longer told apart by colour alone in the admin panel.** Each badge now shows a tick when it is on and announces its state to a screen reader.
- **The daily-limit refusal is written for whoever hit it.** It used to name the internal setting key and tell a plain member to go and change it in Settings — something they cannot see. The key still travels in the structured `setting_key` field for operators and API clients. It also said "needs 1 solves".
- **A rejected file no longer shows Pydantic's own error dump.** Uploading a JSON that is not an optimization problem produced the library's raw text: type codes, a link to errors.pydantic.dev, and a slice of the uploaded file quoted back at whoever uploaded it. It now names which fields are missing and nothing else. The same wording reaches three other places that were pasting raw validation output.
- **Dates follow the language of the page, not of the browser.** Every date in the product went through `toLocaleDateString()` with no locale, which reads the browser's setting. Someone using the app in Spanish on an English system saw `8/18/2026`, and that is not merely the wrong language: `5/8` reads as 5 August to them and means 8 May. Thirty-one places across twenty-eight screens now format through the page's locale. The trigger list and the run history also had their relative times ("Just now", "Yesterday") hardcoded in English; those are translated too.
- **Bad JSON in the dataset editor is reported in the reader's language.** The message came from the JavaScript engine: English, written for a developer, and in one of its shapes it quoted the broken text back at whoever typed it — inside a Spanish page. It now says the line and column when the engine gives one, says so plainly when the text ends before it is finished, and never repeats the engine's wording.
- **The close button on every dialog is translated.** Its only name was a hardcoded "Close", which is what a screen reader announced on a page in any of the other four languages.
- **The admin executions page now shows the whole platform, as its heading always claimed.** It was calling the organization-scoped list, so an admin saw only their own organization's runs: 1,176 of 1,234 on the development database, with 58 belonging to three other organizations and simply missing. Every row now names the organization it belongs to — that column had been empty on every row — and the header reports the real total and the real average, computed over everything the filters select. The average used to be taken over the twenty rows on screen and printed with nothing marking it as a sample: 6.15 seconds where the truth was 761 milliseconds.
- **Comparing two runs of different models now says so.** The page compared any two executions it was handed: a shipping-cost run against a 150×150 assignment run came out as "Objective Delta +238" with all 22,650 variables listed as added, and none of those numbers meant anything. A notice above the summary now names both models and says what to distrust. It is a warning, not a refusal, because comparing a model against a fork of it is worth doing — there the variable names still line up.
- **The "Run Again" button on an execution now says what it does.** It never ran anything: it opened the model's Solve tab, and the execution count stayed exactly where it was. It is labelled "Open in the studio" now. Re-running is on the Solve tab, where the solver and the time limit are chosen.
- **The admin panel now counts an adoption the same way everywhere.** The dashboard tile and the author-analytics page each defined it for themselves and disagreed under the same word: on the development database the tile said 112 adopted and the page said 2. The tile was counting every project tagged as coming from the marketplace, including 105 that record no source at all; the page was dropping two thirds of the real ones because a nullable column was compared with `!=`, which is never true against NULL in SQL. Both now read 6.
- **The Author Leaderboard lists every author, not only the adopted ones.** It was built from the metric it ranks by, so an author with published models and no adoptions did not exist as far as the panel was concerned — and on the 30-day period the page opens on, it read "No author data available" on a platform with 112 listings. Authors now appear with a zero and are ranked by adoption.
- **An archived model can no longer be changed.** Archiving is the platform's soft delete, and nothing enforced it: an archived model could still be renamed, edited, committed, re-solved and even published to the public marketplace. The model list simply stopped linking to it, and the URL underneath still worked. Every write now answers 409 with "This model is archived. Restore it before making changes." Reading an archived model, restoring it and deleting it for good are unchanged.
- **Opening an archived model in the studio now says so.** A banner across the top of the workbench names the state and carries a Restore button, the model name becomes read-only, Solve is disabled, and nothing is autosaved. Before, the workbench opened as if the model were live.
- **CBC now keeps the time limit a solver comparison promised every solver.** It was measuring that limit in CPU seconds while the table reported the clock, so on a hard model given 10 seconds it searched for 14.5 and came last partly because it had been allowed to run longer. Comparisons involving CBC are worth re-running.

### Security
- **A browser session ends when the account or the organisation is switched off.** Only the API-key path checked that both were live. Deactivating an organisation, or deleting a user — which is a soft delete — cut off that account's keys and nothing else: the person kept reading, kept creating models, and could sign in again. An administrator who pressed either button believed they had cut somebody off.
- **An administrator cannot switch off the organisation they belong to.** Now that the switch works, pressing it on your own row would lock you out of the panel you pressed it from.
- **A workspace role is the role you hold in the workspace the model is filed in.** The check read the workspace named in the query string, and the caller writes the query string: a viewer refused an edit with "you need the editor role" sent the same request without that one parameter and it went through, and archived the model the same way. Every workspace role was decorative for anybody in the organisation. The model's own workspace decides now, on every route that loads a model, and somebody who is in no workspace of it cannot even read it. A model filed in no workspace stays organisation-level, as before, and the organisation owner reaches every model whatever workspace it sits in.
- **Reporting a review is one voice per person, and never your own.** The report button wrote straight onto the review: it raised the flag and replaced the reason with whatever arrived. So a reviewer could report their own review, one person could report the same one as many times as they liked, and when two people reported it the second reason replaced the first — a moderator read one sentence with no name on it and no idea how many people had complained. Each report is its own record now. Reporting again updates your reason instead of adding a voice, reporting your own review is refused with a reason that says to delete it instead, and the moderation list shows how many people reported each review and who.
- **An author cannot rate their own model.** Both gates on a review — bring the model into your studio, run it once — take a minute on a model you published yourself, so an author could put five stars on their own listing and the marketplace showed that as its average. The rule is the organisation, not the person, so a colleague cannot do it either.
- **A logo or a screenshot has to be an image, not just claim to be one.** The check read the type the browser declared, so a text file named `logo.png` passed it and failed deeper in, reaching the author as an internal error. The size is also read from the upload before it is pulled into memory, instead of after.
- **A workspace of another organisation answers 404 on every one of its pages.** The role check let the owner of any organisation through for any workspace id, because owning your own organisation was the whole test. The member, audit and invite lists answered 200 with an empty body instead of 404, and a new page under that path that filtered by workspace alone would have served another tenant's rows.
- **An invitation cannot be accepted from another organisation.** It answered "Successfully joined workspace", put the outsider in the owner's member list, and then every page of that workspace answered 404. That is the path of an invited person with no account yet: signing up opens an organisation of their own.
- **A scenario, a version and a run are behind the same wall as the model.** The wall went up on the model's own routes, and everything hanging off it kept checking only the organisation. Somebody in the organisation who is not in the workspace was refused the list of scenarios and still read any one of them, with its values, by its id — and could open a committed version, list the model's runs, open one, read its analysis and its insights, and export the whole problem. The organisation-wide run history hid nothing either. Every one of those refuses now, and the run history leaves out what sits behind a wall.
- **A trigger, its schedule and a solver comparison stand behind the same wall.** A trigger is filed in a workspace of its own, and only the organisation was checked. Anybody in the organisation could open a trigger of a workspace they are not in, rename it, switch it off, delete it, and read or delete its cron schedule — so somebody else's nightly run stopped without them knowing. A comparison of a walled model showed its whole table and could be cancelled. Both lists now leave out what sits behind a wall, instead of naming rows whose page refuses to open.
- **A running solve and a comparison matrix are behind the wall too.** Four routes reach a run by the identifier of the background job rather than by the run's own, and they asked only which organisation it belonged to. So somebody outside the workspace could watch a walled solve and stop it. Running or previewing a walled model was open the same way, which also spends the organisation's daily quota. Every route of a comparison matrix, and the list of matrices, had never had the wall added at all, and starting a comparison on a walled model was open the same way.
- **A model can no longer be created inside another organisation's workspace.** The workspace named in the request body was written to the row without any check; only the one in the query string was checked.
- **A trigger's webhook address is checked when it is saved.** An address on a private, loopback or link-local network was accepted by the form and then silently dropped at delivery time, so the run read "completed" and the result went nowhere. The form now refuses it and says which address it resolved to.
- **An administrator cannot remove its own access.** Clearing your own Admin tick answered 200 and the next request answered 403; only another administrator or the database could undo it. Deactivating and deleting your own account are refused the same way.
- **A password of one repeated letter is refused.** Signup showed a strength meter that scored twelve identical lowercase letters as "Weak" and then created the account anyway: the only rule anywhere was a length of twelve. Length is not variety, so a password now needs a capital, a digit or a symbol somewhere in it — checked on the server, where it counts, and in the form, so it is said before the round trip. Resetting a password follows the same rule.
- **A name that starts with `=` no longer runs as a formula in an exported CSV.** Model, dataset and variable names go into three exports, and a spreadsheet treats a cell opening with `=`, `+`, `-` or `@` as a formula. Such a cell is now written as text. Numbers keep their sign.
- **A user can no longer mint unlimited API keys.** There was no cap: 20 creations in a row all succeeded. Past the limit the endpoint now answers 409 and names the number, revoking a key frees a slot immediately, and an expired key occupies none. The ceiling is a platform setting (`AUTH_MAX_ACTIVE_API_KEYS_PER_USER`, 25 by default) an admin can raise or switch off.
- **Signing up no longer leaves an API key in the browser's local storage.** The signup response carries an account API key, and the page stored it. That left a live, non-expiring credential on the machine of everyone who ever signed up, and the app then sent it as a Bearer token on every request — while every other session in the product runs on cookies. The key was never shown to the user either; keys for programmatic use are still minted, and revealed once, under Workspace → API keys.

## [3.6.0] - 2026-08-19

### Changed

- **The two executions list endpoints no longer return `input_data` and `result_data`.** `GET /api/v2/models/executions/all` and `GET /api/v2/models/{id}/executions` serve a row without the run's payloads; `GET /api/v2/models/executions/{id}` still serves both in full. If you read either field from a list, read it from the detail endpoint instead. Rows gain `trigger_name`, which is the one value the payload was being read for.

### Fixed

- **Browsing the marketplace reaches every published model.** Paging through the catalogue served some models twice and never showed others at all: on a catalogue of 109, walking every page reached only 99 of them under the default sort. Any model published but never executed, or never rated, could sit in the part that was skipped.
- **A model file too big for the server to store is refused, instead of being quietly cut short.** An import above roughly 27 MB lost whatever did not fit, with no warning and an HTTP 200: the solver then read a valid-looking file that was not the one you sent, and returned a confident answer to a problem nobody had submitted. Such an upload now fails with a message saying the file could not be stored.
- **Two people editing the same model no longer overwrite each other in silence.** The second save used to win automatically while both screens still said Saved, so the first person's work disappeared with nothing to show for it. Autosave now stops when somebody else has changed the model, says so, and offers to overwrite only if you choose to.
- **Restoring an old version asks before throwing away uncommitted work.** It used to discard it without a word, while a message claimed the work had been kept as a checkpoint. Nothing of the sort was ever saved. You are now shown what is about to be lost and can cancel; the message no longer promises a checkpoint that does not exist.
- **Custom Solve shows the answer.** The panel gave you a status, an objective and a time, and never the values of the decision variables — which is the thing you ran the solver for. It read a field the API does not send, so the block was empty on every solve since the page shipped.
- **The executions list loads in a fraction of the time.** Each row carried the whole compiled problem and the whole solution: 37 MB of JSON for one page of twenty rows, up to 90 MB, and 6.2 s to paint six columns. Rows now carry only what a table shows.
- **The admin dashboard names its model count for what it counts.** The tile titled Models showed the number of marketplace listings, so on a platform holding 204 models it read 112 and the ones never published were nowhere in it. It now says Marketplace models.
- **A comparison survives a reload, and can be sent as a link.** Its id now lives in the address bar. Reloading the page used to throw the whole comparison away with no list, link or button anywhere that could reach it again, even though every comparison is stored.
- **The fastest solver appears in the chart of how long each solver took.** A solve of a millisecond or less landed exactly on the axis origin, so its bar had no length and its number had nowhere to go: the row badged Fastest was the one missing from the picture.
- **A model with no solution is no longer announced as solved.** An infeasible or unbounded model finishes its run correctly, and the studio greeted that with a green tick and the word Solved, directly above the line reporting infeasible. It now says the run finished without a solution and keeps the figures visible.
- **A solve stopped by its time limit can be explained like any other.** When the solver ran out of time but had already found a workable answer, the explanation was withheld — the run was treated the same as one that found nothing at all.
- **Resetting your password unlocks an account locked by failed attempts.** The reset is what the app offers as the way back in; it reported success and left you locked out until the lock aged out on its own.

### Security

- **A failed solver no longer prints the server's file paths into the results table.** When a run failed, the message shown to whoever started the comparison carried the temporary path the solver had been handed, and a process failure brought its whole command line with it. The solver's own words are kept, because they say what went wrong; the paths are reduced to the file name.
- **An email address means one account, whatever case it is typed in.** Signing up with the capitalised form of an address already in use was accepted and created a second account in a second organisation, and signing in with capitals took you to it. Addresses are now trimmed and lowercased everywhere they identify a person, and the database refuses to store any other form. Installations with addresses that differ only in case must merge them before upgrading: the migration stops and names them rather than choosing for you.
- **A password reset link now works once.** It kept working for its whole hour, so anyone who saw the link afterwards — a forwarded mail, browser history, a mail server log — could keep changing the password. Using a link now spends it, and any other link issued earlier stops working at the same moment.

---

## [3.5.0] - 2026-08-18

### Added

- **Solver Comparer.** A new page runs one problem on several solvers and puts what each of them did side by side: result, objective, gap, time, branch-and-bound nodes and iterations. Every solver receives the same time limit, the same gap tolerance and the same thread count, and they run one after another on one machine, so the times mean something. The conditions and the machine are stated above the table, and the times are only claimed to be comparable inside that one comparison.
- **A solver that cannot run your model says so, in its own row.** Integer variables it does not support, quadratic terms it cannot express, a solver that is not installed — each gets a named reason instead of an empty cell.
- **The comparison says whether the solvers agree.** When two of them reach the same objective with different variable values, the page says outright that both are right and the model has more than one optimal solution, instead of leaving a reader to conclude that one solver is broken.
- **The comparison says what the problem is and how much work each solver did.** The table carries the best bound each solver proved beside its objective, the search time beside the total so the model-building share is visible, and how many times slower each solver was than the quickest. Above it: the problem's class and its size.
- **Compare a model from the studio or a file you upload.** MPS, LP, CIP and JSON are accepted. An uploaded problem lives only inside its comparison and is deleted with it; it is not saved as a model.
- **Two more solvers: CBC and GLPK.** Both are free and open source, both solve linear and mixed-integer models, and both can be picked for an ordinary solve or added to a comparison. Each reports its own iterations, nodes, gap and best bound, so no column of the comparison table is blank because of them. GLPK is single-threaded and the picker says so, since that is usually why it comes last on time.
- **CBC and GLPK run as separate programs, never linked into JAOT.** GLPK is under the GPL and JAOT is under the Apache License; keeping them apart is what lets the two ship together. The licences page and `THIRD_PARTY_LICENSES` state it, with the source of both.
- **Compare several datasets at once, from the model's Solve tab.** A matrix crosses the model's datasets with the solvers you pick: datasets down the side, solvers across the top, one measure at a time — time, objective, gap, nodes or iterations. Each cell is shaded against the best of its own row, and clicking a row opens the full comparison for that dataset. Below the grid: which solver came first most often and which dataset cost the most.
- **Three charts under every comparison.** How much room each solver had left between its answer and the bound it proved, which is what a run stopped by its time limit is really reporting; the total times on a logarithmic scale, because a comparison routinely spans two orders of magnitude and a linear axis presses every fast solver flat against zero; and, when it is a real share of the wait, how much of it went into building the solver's model rather than searching. A solver that ran but is missing from a chart is named underneath it.
- **Launching a matrix is instant, whatever the model's size.** The compiling happens on the worker, one row at a time, instead of inside the request. On a model of 22,500 variables, launching three datasets against four solvers went from 28 seconds to a little over 2 — and a launch can no longer be cut off by a proxy while the work carries on behind it.
- **A dataset that does not fill the model fails its own row.** The rest of the matrix runs, and the row stays in the grid saying what is wrong with that dataset. A model that does not compile at all is still refused outright, because every row would fail the same way.
- **The matrix says what it will cost before it runs it.** The number of solves is the datasets times the solvers, not their sum, so the launch shows the total and the worst-case wait and asks for confirmation. Every solve counts against the daily quota, and a matrix the quota cannot cover is refused whole rather than run halfway.
- **The comparer is in the API and in MCP.** Eight endpoints cover both shapes — one problem against several solvers, and the matrix — with a documentation page that spells out the request, the response and every error. Four of them are also MCP tools, so an agent can launch a comparison and read the table back. That takes the tool count from 30 to 34.

### Changed

- **A Concepts page in the docs.** Model, problem, JModel source, dataset, template, generator, marketplace model, solver, execution, comparison — nine words that sound interchangeable and are not, each in one line, with a table at the end saying which one you actually need for what you are trying to do.
- **Automatic solver choice no longer depends on a solver being installed.** It preferred HiGHS or SCIP by name and would hand back a solver that is not in the image, leaving the caller with an error about a solver they never chose. It now substitutes the best available one that can express the model, and says which and why. CBC and GLPK are substitutes rather than candidates: neither reports shadow prices, so choosing one for a user who picked "automatic" would quietly remove their sensitivity analysis, and GLPK is single-threaded — on a 1,342-variable plan the others finished in seconds while it ran its whole time limit without an answer. Name one explicitly, or use the comparer to find out which fits your model.
- **Run a comparison again without filling the form in twice.** Repeating it against the same model is the normal thing to do after a change, and it took retyping every choice.
- **Every matrix a model has run can be opened again.** The section restored the last one and the earlier ones were unreachable, although the platform had been listing them all along. A picker beside the status now switches between the last twenty — a matrix run before a model change is the only thing that says what the change cost.
- **A comparison table can be downloaded as CSV or JSON.** With five solvers and a dozen datasets a grid is sixty cells, and they belong in a report or a notebook. The CSV writes one line per solver, or one per dataset and solver for a matrix, with raw numbers whatever language your browser is set to — the table on screen follows your language, but a file that did the same would break a column in the middle of a number.
- **The comparer lists the organization's models, not only your own.** JAOT is collaborative and every other model picker already listed the organization's. Here it asked for your own, so anyone whose models were created by a teammate opened the page to an empty dropdown with nothing saying why. The dropdown also says so now when there really is nothing to pick.
- **A comparison records which version of each solver produced its numbers.** It already recorded the machine. Six months and a rebuilt image later that was not enough: seconds measured against CBC 2.10.12 say nothing about 2.11, and a stored table with no version on it could not be reproduced or explained. Every row now carries the build that ran it, and the solver list reports each version too.
- **The comparison picker no longer offers a solver that can never take part.** Hexaly needs its own container image and licence, and the comparison runs every solver on one machine from the base image, so Hexaly could be ticked and then came back as a row saying "not supported". It is now shown greyed out with the reason written next to it, in both the standalone comparer and the matrix. Shown rather than hidden: a solver that the ordinary solve picker offers and this one silently omits reads as a fault.
- **The solver picker describes each solver in your language.** The translations were already there in all five languages and nothing was reading them, so every user saw the English line the API sends.
- **The lint gate covers every directory the pre-commit hook checks.** CI looked at the application and the migrations only, so warnings could pile up unseen in `scripts/`, `deploy/` and `tests/`. All five are now checked in CI as well.
- **The ruff version is pinned instead of floating.** CI installed whatever release was current, so a new ruff could turn the build red without anyone touching the code. It happened once; now CI and the pre-commit hooks use the same pinned version.

### Fixed

- **Warm start works.** Re-solving from a previous run's solution had been loading nothing at all: the solution is stored under one name and the loader asked for another, so every warm start ran cold. The only sign was a line in the log and a "warm start used: no" that read as the solver's own choice. A stored run now also records whether it started from a previous solution, so its history says so too.
- **CBC no longer claims it proved an answer it did not.** When CBC printed no bound, the answer was taken as its own bound, so a run cut off by the time limit came back with a gap of 0% and read as proven optimal. It now reports no bound unless it actually finished, which is what GLPK already did.
- **A model that cannot be compared says so in a sentence.** A model stored in a shape the platform does not accept produced a screenful of raw validation output. It now names the model, says the same model would fail an ordinary solve too, and lists up to three problems.
- **A comparison is titled with the model's name.** It used to show the name stored inside the problem, which in real models is often an exporter's leftover like "obj".
- **Stopping a comparison no longer freezes the column still being solved.** The solver already running cannot be interrupted; its row stayed on "Running" until the page was reloaded.
- **HiGHS now reports how much work it did.** Iterations, branch-and-bound nodes and the final gap came back empty on every HiGHS run, so those columns were blank wherever SCIP filled them in. A node count is still left out for a plain linear problem, where there is no search tree to count.
- **Changing the thread count no longer breaks every later HiGHS solve.** HiGHS decides how many threads it will use the first time it runs and keeps that decision for as long as the server process lives. A later solve asking for a different number was accepted and then produced nothing at all — an empty result reported as a solver error, with no explanation. The thread count is now held at whatever the first solve used, and a request to change it is refused with a warning in the log instead of quietly failing the solve.

## [3.4.1] - 2026-08-13

### Changed

- **The home page's worked example is an industrial one now.** The solve, the infeasible model and the JModel source all run on one power-electronics plant planning a quarter — seven product families competing for SMT line hours, burn-in chambers, microcontrollers and SiC modules — instead of a workshop making chairs and tables. Still real solver output; now at a scale a planner would recognise.
- **The AI assistant on the home page formulates that same plant**, and the JModel section spans a planning horizon: fourteen lines of source shown grounding into ninety-one variables and into twenty thousand.
- **The hero replays a 48-stop route** rather than a 24-stop one, and skips the improvement steps too small to see — the search now finishes in about half the time and reads like a delivery round.
- **The contribution rules state the migration policy that is actually in force.** The pull-request checklist and three documents still required migrations to be additive-only, a rule that was dropped in early August. What applies now: write a `downgrade()` that works, and if a change cannot be undone, take a database backup before deploying, because a rollback restores the container image and not the schema.
- **Database migrations are linted like the rest of the backend.** Nothing had ever checked them, so `ruff check infra/` now runs in CI and in the pre-commit hooks.

## [3.4.0] - 2026-08-08

### Added

- **The home page now shows JModel.** Nine lines of model source sit beside the mathematics they compile to, and the same nine lines are shown building a four-variable model and a four-hundred-variable one — the notation comes from the real compiler, rendered before the data is applied.

### Changed

- **The home page opens with a real optimization instead of a screenshot.** The hero replays an actual solver run: a 24-stop route that improves 68.5% from its first answer to the proven optimum, with the gap closing to 0.00%. Every figure on it comes from the solver, and it still reads with JavaScript off or motion reduced.
- **The analysis section shows a solved plan rather than describing one.** It walks through a real production instance where the highest-margin product is built zero times, because it draws hardest on the two resources that run out — the utilisation and contribution figures are the same ones JAOT reports after any solve.
- **The infeasibility section works through a model that genuinely has no answer.** Four rules go in, and the same deletion filtering the product uses reduces them to the two that contradict each other, clears the other two by name, and states how much more of the scarce resource would make it solvable.
- **The home page lists the real catalogue instead of six chosen examples**: 102 templates across 34 sectors, counted from the templates themselves, so it stays right as the catalogue grows.
- **The rest of the home page was rebuilt to stop repeating one layout.** The three ways in now show what each one actually looks like — a sentence you type, a template you pick, a tool an agent calls — and the MCP surface reads as an index of its thirty tools.

### Fixed

- **The front page no longer advertises the retired visual builder.** Its hero image and caption still offered the builder as a way into the product, months after it was retired everywhere else.

## [3.3.0] - 2026-08-04

### Changed

- **The README covers what the platform actually does today.** It still described a visual builder that was retired months ago, and undercounted the problem generators. It now also states what you need before installing, how to point an AI agent at the instance over MCP, and how to run the tests and linters.

### Removed

- **The last door to the retired visual builder.** An API endpoint that converted an old builder document into a studio project had no caller left anywhere — the builder area itself was retired months ago. Audited on the reference install before removal: of the ten documents it could still have rescued, nine were empty shells and the one real model dates from June, before the studio replaced the builder.

## [3.2.0] - 2026-08-03

### Added

- **Two model classes the catalog was missing.** *Period selection* places items into periods under per-period capacity: it now powers the mine planning card (net present value with block precedence, plant capacity and a minimum ore grade per period), the forest harvest card (area caps, adjacency between neighboring stands, discounting) and the track maintenance card (every section into a possession window before its safety deadline). *Network design* buys candidate edges so the network survives any single link failure — the redundancy card returns a cheapest two-connected build instead of a zero.
- **What-if analysis by real re-solves** — the analysis panel can now answer "what would one more unit actually buy me?" by perturbing the solved model and solving it again: RHS ranging on the top binding constraints (read as a tornado chart) and decision regret (what it costs to overrule a binary decision). Every number is measured on the real MIP, not on an LP relaxation. Runs on the solver queue under a configurable budget; partial results are labelled, never padded.
- **"Explain this to me" on the what-if analysis** — the assistant reads the measured scenarios back in plain business language, and is constrained to the scenarios that actually ran. Opt-in and cached per execution.
- **Advanced-model toggle on every AI surface** — both chats, the three explainers, "Generate with AI", "Explain this model" and the version-diff explanation. Off by default and remembered per user, since the advanced model costs more per call.
- **The assistant answers in your language** — chat replies and every explanation now follow the locale you are browsing in, across all five languages. Identifiers (variable, constraint and set names, expressions, JModel source) are quoted exactly, so explanations still match the screen.
- **Solvers declare what they cannot do** — `GET /solvers/available` reports each solver's capabilities and the interface acts on them: the picker names what your choice will not give you before you solve, and the Sensitivity and Live Solve panels say the solver computes no shadow prices or streams no progress instead of appearing to fail.
- **Analysis tools over MCP (26 → 30)** — agents can now ask what is saturated, why a model is infeasible, and what one more unit of a limit is worth. The plain-language explainers stay out by design: an MCP client is already a language model.
- **Family-level KPIs in the post-solve analysis** — the exact analysis aggregates by constraint family (share of binding rows, slack, utilization) and by variable family, so a 10,000-row model reads like a ten-line summary.
- **A home for what you publish** — "What I Publish" collects an author's listings, how they are being found and adopted, and the reviews people left, in one place under the workspace. It is written for the first week as much as the thousandth: with little traffic it says what it knows in a sentence instead of drawing a chart of one colour, and it never presents a partial figure as a total.
- **Take a listing down, and put it back** — a published model can be withdrawn from the marketplace and restored later. Withdrawing keeps its adoptions, runs and rating, so restoring is one click; models other people already adopted are unaffected, because adopting copies the model rather than pointing at the listing.
- **Ask for the verified badge** — the request, the admin review queue and the badge all existed, but nothing let an author actually ask. The request button now sits on the organisation profile, where the badge status is shown.
- **Reviews you received, in one list** — reviews used to be readable only one model at a time, on each model's public page.
- **Public roadmap** — `docs/ROADMAP.md`, linked from the README. The frozen JModel grammar now ships as `docs/JMODEL_GRAMMAR.md`.
- **Connection-pool metrics on `/metrics`** — the database pool now reports how many connections are in use against its ceiling, with alerts before saturation. Previously the only sign of a full pool was requests starting to fail.
- **Automate a model you actually built** — a trigger can now fire a model from the studio, pinned to one of its committed versions. Until now a trigger could only point at a document from the old visual builder, which the studio does not create, so nothing built since the studio became the place you build models could be automated at all. Triggers made before this keep working and firing exactly what they always did.

### Changed

- **Lot sizing prices production against the demand still ahead.** The setup linking constant declines over the horizon instead of sitting at total demand for every period — same model size, same optimum, and measurably less for the solver to prove (root bound 3675 → 5968 on the reference instance).
- **The Sensitivity tab now holds the sensitivity analysis.** The what-if — the one that re-solves your model to measure what a unit of headroom is really worth — sat at the bottom of the Results tab, below five other sections, while the tab named Sensitivity showed only the LP-relaxation shadow prices. The what-if now opens that tab, with the shadow prices underneath as the approximation they are.
- **The same shadow prices no longer appear three times on one page.** They were listed in the Sensitivity tab, again inside the solution explorer, and again at the foot of the analysis — the middle copy untruncated, so a 685-constraint model printed all 685 rows there. One list remains, in the Sensitivity tab.
- **Comparing two runs no longer means typing their ids.** The side-by-side comparison of two executions was a finished screen with nothing linking to it: the only way in was pasting two ids into a text box on the analytics page. Pick two rows in the executions list instead. Multi-objective solving and custom solve were in the same position — complete pages nobody could reach — and now have their own entries in the sidebar.
- **JModel is part of the product, not an option.** The declarative editor, the Datasets tab and scenario runs shipped behind a switch that was off by default, from when the compiler was brand new. Every fresh install therefore started with no Datasets tab and no scenarios, and nothing on screen said why. The switch is gone: all three are simply there.
- **The template list is paged, and lighter.** It returned all 102 templates in one 90 KB response; the long descriptions alone were 59% of that, and the detail endpoint already serves them. Listings now carry the short description and come 25 at a time (`page` / `page_size`, up to 200), which takes a first listing from about 22,600 tokens to 2,900 for an assistant browsing what exists.
- **Validating a model reports every problem at once.** It stopped at the first one, so fixing a hand-written model cost a round trip per mistake — and while you were looking at the objective, nothing said the constraints and the bounds were wrong too.
- **Capacity limits are the operator's to set.** JAOT no longer decides how large a model may be, how many solver threads you may use, or how long you may solve. Expression and source size caps are removed, request-body size moves to `MAX_REQUEST_BODY_MB` (unlimited by default), the JModel grounding budget becomes the `dsl_max_grounded_elements` setting, and no plan limit has a ceiling in the admin panel. **0 means unlimited** on all of them. A 1000×1000 model (905,400 variables) now solves where 500×500 used to be rejected. Limits that protect a real external cost — the AI request caps, billed per token — are unchanged.
- **Limit errors name the setting to change** — they used to return `upgrade_to` / `upgrade_url` pointing at a checkout page removed with billing. They now carry `setting_key`.
- **The AI assistant runs on Claude Sonnet 5 / Opus 5** at the same list price per token, using adaptive thinking with an `effort` hint (`LLM_THINKING_EFFORT`). A data-only migration moves existing installs, leaving deliberately pinned models alone.
- **The server no longer stalls itself while it answers** — 113 endpoints did synchronous database work on the thread that serves every other request; they now run on a worker thread. Uploads, file imports, PDF extraction and model exports moved off it too, so one large file no longer freezes the server. Recorded as ADR-009.
- **Foreign keys are indexed** — 18 columns on live paths had no index, including the one every user lookup uses to scope by organisation.
- **Security gates are back in the pipeline** — dependency auditing and static analysis stopped running when CI moved to GitHub Actions while the documentation still claimed they ran.
- **Routing variable names are readable** — arc variables in pickup-and-delivery models now group by family in the solution view and carry family-level KPIs, instead of rendering as an unstructured wall.
- **The Sensitivity tab collapses degenerate shadow prices** — in a MIP most constraints often share one shadow price, so a per-constraint bar chart carried no information. Identical values now collapse to one row with a note pointing at the exact analysis.
- **"Derive draft" respects JModel's model/data separation** — deriving a saved project produces the general formulation plus a generated dataset, instead of inlining 22,500 values into the source.
- **One set of limits for the instance, instead of four plan tiers.** The tiers outlived the paid plans they came from and had drifted into four identical copies. Organisations keep their plan label; what they may do is now decided in one place. Existing installs keep whatever numbers they had configured — the migration carries across the value that restricts nobody.
- **The admin settings panel is grouped by what you came to do** — Instance, Access, AI, Solver, Email, Advanced — instead of by which table a value lives in. Search covers every setting rather than half of them, each field shows the default it would return to, and tabs are built from what the server actually offers, so a setting can no longer exist without a place to edit it. Twenty-eight were in that state, the RAG configuration among them, reachable only through SQL.
- **A derived JModel says why it came out long.** Deriving a draft from a model with no indexed structure writes one line per variable, which is correct but reads like a wall — and nothing told you whether that was inherent to your model or something you could change. Usually it is the naming: an index needs a separator, so `x_1` reads as a family and `x1` is one whole name. The draft now says so, and which names to rename, but only when several variables share a prefix — a lone `co2` is a name, not a family missing an underscore. When the blocker is structural instead — say one variable of a family with a different bound than its siblings — the draft names that.
- **The API documents what it returns.** Forty-four endpoints answered with an undeclared object, so the reference described them as "any JSON" and generated clients had to guess — including the solve queue, the template catalogue and most of the admin surface. All of them now publish their response schema, which is what the generated TypeScript client and the OpenAPI reference are built from.
- **The author endpoints are named after authors.** ⚠️ **Breaking:** `/api/v2/seller/*` is now `/api/v2/author/*`, the admin route is `/admin/marketplace/author-analytics`, and its `sellers` response key is `authors`. There is no alias — the old paths return 404. Selling stopped existing when billing was removed; the surface kept the word for two releases. Anything generated from our OpenAPI schema picks this up by regenerating.
- **The model list says what is published.** Each row now carries whether it is on the marketplace, so you no longer have to open a model, or the marketplace itself, to find out.
- **One set of request limits for the instance.** The per-minute and per-day limits were the last thing decided per organisation: the numbers were copied onto each organisation when it signed up, so editing them in the admin panel changed what the *next* organisation would get and nothing about the ones already there. They are now read from settings on every request — an edit applies everywhere, immediately, including to organisations created years earlier.

### Removed

- **Twenty-three settings that changed nothing.** Some had no reader at all — a gzip threshold the server hardcoded past, two metrics counters, four ID prefixes, both rate-limit windows. Others the panel let you edit while the value was really taken from the environment file: bind host, port, worker count, the Celery retry settings and the database URL. Each one looked like a working control.
- **`LLM_THINKING_BUDGET_TOKENS`**, deprecated last release in favour of `LLM_THINKING_EFFORT`.
- **The plan-tier editor.** Instance limits are ordinary settings now, so the tier table and the loose fields no longer render the same values twice on one tab.
- **The solver "Pool Size" setting.** It configured a thread pool that nothing builds — the pool existed for the in-request solves that moved to the queue a release ago, and no code has asked for it since. The panel offered the control anyway, down to a help text explaining when a change would take effect.
- **Ninety-eight settings rows left behind by billing, the paid tiers and last release's clean-up.** Code had stopped reading them long ago but nothing deleted them, so the table held twice what the panel could show. Anyone querying the database directly now sees exactly the settings that exist.
- **The plan label.** An organisation's "plan" stopped deciding anything when billing was removed and the four tiers became one instance-wide profile — it survived as a word printed on badges, in the sidebar and on the admin list, and as a field you could pick at signup that changed nothing. It is gone from the interface and from the API: what an organisation may do is decided in one place, and no longer looks like it depends on which tier it is on. Per-organisation request limits went with it — the admin pages no longer show two numbers that are not the ones being enforced.
- **The pre-fusion marketplace tables.** The two tables a model used to be split across, and the columns pointing at them, were replaced a while ago by a single model with a marketplace facet — but they stayed in the database, empty, alongside six columns left by billing. They are gone. Older runs keep the reference that identifies which model they came from, so nothing disappears from your history. **This one changes the database irreversibly:** rolling back to a previous release restores the code, not the tables.

### Fixed

- **Solve analytics reads honestly on a first day, not just after thousands of runs.** A success rate over a handful of executions shows as the plain ratio ("5/6") instead of a one-decimal percentage, a distribution where every run shares one status reads as a sentence instead of a donut of a single colour, and one or two days of activity say so instead of posing as a trend — the same quiet-when-sparse rule the author area already follows.
- **The maximum-flow card now proves its answer.** It shipped zero costs and a supply equal to the known result, so the model merely verified that value and reported an optimal cost of 0. The objective now is the flow itself, demonstrated by the solver against loose bounds.
- **Cutting stock enumerates every maximal pattern**, not single-item shapes plus one arbitrary pair — its "optimal" is the true optimum at catalog scale, and if an instance ever exceeds the enumeration cap the answer says the pattern set was truncated instead of staying silent.
- **A covering model with an uncoverable element refuses instead of approving.** It used to skip that element's requirement and answer "optimal" with the element uncovered — the one thing a covering model exists to prevent.
- **The food production-line and dye-batch cards read their own numbers.** Production lines were not a recognized resource list, their available hours defaulted to 40 and every job to 8 hours — so budgets and durations the cards shipped were silently replaced by defaults. The line card's description also no longer promises changeover sequencing the model does not do.
- **A mixed fleet no longer plans around its smallest vehicle.** In vehicle routing, the subtour bookkeeping used each vehicle's own capacity as a safety margin over customer pairs it never visits, so one small van in the fleet silently capped every truck's route at the van's capacity — a trivially feasible delivery plan came back infeasible. Nothing held a vehicle to its own capacity either, only to the fleet's largest. Both fixed; single-type fleets behave exactly as before.
- **Six scheduling cards now schedule.** Their single-list inputs (forest stands, mine blocks, trial phases, renovation tasks…) were fed to both sides of a worker-to-shift assignment, so the served model assigned the list to itself and answered nothing the card asked. They now plan start times — and honestly: crew limits are real constraints and declared task dependencies are honored. The renovation example answers a ten-day plan (nine of critical path, one more for the three-crew limit) instead of "everything starts at once, done in five".
- **Three blending cards priced their blend at zero.** Per-litre and per-tonne costs went unread — buying was free — and the batch or tonnage target only capped the mix, so producing nothing satisfied every quality spec. The ore card now answers a real cheapest blend meeting its iron, silica and moisture specifications.
- **The timber transport card moved nothing and called it optimal.** Once its routes were recognized, the depot and mill lists were thrown away and every supply read as zero. Networks with more supply than demand were also infeasible outright; sources may now keep their surplus.
- **Two inventory cards answered a total cost of zero.** Their SKU lists fell through to a single-item reader that found no demand at all. Multi-item lot sizing is real now — per-SKU ordering, whole batches where declared, and a shared-reactors limit — and the batch-planning example carries opening stock, without which its own first week was impossible on two reactors.
- **A variable with digits mid-name no longer breaks the solve.** A name like "aspirin_500mg" was rewritten as an implicit multiplication ("500*mg") and the model failed on a variable it never declared.
- **Supplier and material names that extend each other stay apart.** Procurement matched rows by name prefix and suffix, so material "steel" absorbed every "stainless_steel" purchase and a supplier's capacity was consumed by its namesakes.
- **Talking to the server over MCP survives a pause.** The protocol handshake issued a session that lived inside one worker process, so on a deployment with several workers a client's next request usually landed on a worker that had never heard of it and was refused — measured at three failures out of four, invisible in back-to-back calls because keep-alive pins a connection to one worker. Sessions are gone: every MCP request is complete in itself, and a client still sending its old session id is simply accepted.
- **Validating a model catches what the solver would reject.** An expression with no right-hand side, a doubled comparison operator or an unclosed parenthesis came back "valid, 0 errors" — and the solve then failed on the very expression validation had approved. Every expression is now parsed exactly the way the solvers parse it, so a green validation means the model will build.
- **A mistyped argument is an error, not a silent success.** Writing a project draft with a wrongly named field returned the project as if it had saved — and saved nothing, so the follow-up commit sealed an empty model. The write requests of the agent-facing tools now reject unknown fields with a validation error that names them.
- **No more −1e+99 served as a shadow price.** When the solver has no dual value to give for a row — two constraints sharing one name is one way to get there — it answers with an internal sentinel, and that number was published as a price, poisoning the derived reduced costs with it. Sensitivity now reports no value rather than an impossible one.
- **An account can actually be deleted.** Removing an organization tripped over its own API keys with a database error, and an audit found seventeen more references across the schema that would block the same deletion. Everything that is the account's data now dies with it; work created for the organization outlives its creator, unattributed.
- **Reduced costs and shadow prices no longer contradict each other.** They sit side by side on the Sensitivity tab and answer the same question from two sides, so they have to add up. When a capacity was written as a constraint rather than as a variable bound, SCIP charged that price twice — once as the constraint's shadow price and again as the variable's reduced cost — while HiGHS reported the same model correctly, so the answer depended on which solver you picked. The reduced cost is now the one your shadow prices imply, whichever solver ran. Runs recorded before this keep the numbers they were given.
- **Three marketplace cards that could not be used are no longer listed.** Demo Logistics, Demo Finance and Demo Manufacturing carried no model at all — no example, no input form, no version — so pressing "use this model" returned an error instead of a workspace. Every one of the 104 cards on the marketplace now opens into a working model.
- **Publishing an adopted model no longer tells you to do something you already did.** A model adopted from the marketplace may only be listed once you commit a change of your own. That refusal was reported as "commit your model, then come back" — to authors who had committed. The rule is now explained up front, before you fill in the listing form, and the two refusals no longer share one message.
- **The triggers page no longer breaks when a trigger fires a studio model.** Automating a model built in the studio became possible in this same release, and the trigger list crashed to an error screen as soon as one existed. The trigger's own page also left "Model" and "Pinned version" blank for those, so it never named what it fires.
- **The two analysis panels agree on which constraints are binding.** One counted a constraint as binding when it sat on its limit; the other when its shadow price was non-zero. Those are not the same question — an optimum can hold a constraint tight and still price it at zero — so the same run was reported as *0 of 21 binding* on one panel and *13 of 21* on the other. Binding now means zero slack everywhere, including for models with integer variables, where it is read from your actual solution rather than from the relaxed problem the shadow prices come from. Runs solved before this update keep the numbers they were saved with; re-solve to refresh them.
- **A tight strict inequality reads as binding.** A constraint written with `<` or `>` and resting exactly on its limit was reported as having slack, because the tolerance and the strictness margin were the same number.
- **The welcome tour shows Triggers.** It hands new accounts a map of the sidebar and left that one out, from back when triggers could not fire a studio model.
- **A trigger pinned to a version with no model says so.** It reported a validation failure listing missing fields instead, sending the operator to debug overrides for a version that has no content.
- **An infeasible run says why it has no sensitivity data.** The Sensitivity tab answered "no sensitivity data available for this execution", which reads like a fault. A model with no feasible solution has no optimum to price, so shadow prices cannot exist for it — the tab now says that, and points at the infeasibility analysis that does explain the run.
- **One review per person per model, enforced.** The rule was checked before writing, but nothing stopped two simultaneous posts from both getting through — the database constraint meant to catch that had quietly stopped applying when models were unified. Duplicates left behind are cleaned up on upgrade, keeping the most recent review of each pair.
- **A busy server now fails fast instead of stalling.** The API would accept four times more concurrent work than its database connections could serve; requests beyond that waited thirty seconds and then errored, and the container health check waited in the same queue — so a slow server was restarted for being unresponsive, moving its load onto the others. Concurrency is now matched to the connections available, the wait is five seconds, and the health check no longer queues behind ordinary traffic.

- **Analytics name where a run came from.** The origin chart knew two of the nine channels a solve can arrive through, so it labelled everything that was not "manual" as "Automatic" — three identical grey entries in one legend, and a wrong word for runs launched by hand from the studio. Every origin now has its own name and colour, matching the badge on the executions list, and the origin filter offers all of them instead of seven.
- **The visual canvas no longer rewrites models it cannot read.** A constraint with variables on both sides or arithmetic among constants — how an AI-written cash-flow model is phrased — was silently reduced to an empty `0 <= 0` row when drawn as nodes, and the drawing then became the model everything else worked from. The canvas now reads general linear constraints exactly, withholds a model it cannot hold exactly (with a notice, like the too-large case), and discards a stored drawing that no longer matches its model instead of trusting it.
- **"Derive draft" tells the truth when it declines.** Every decline — including plain network errors — was reported as "this model has no indexed structure to recover", which was often false. The message now states the actual reason, and a failed request reads as a failure, not as a verdict about your model.
- **The reported-reviews queue opens again.** The moderation page read three fields the server has never sent — among them a per-review report counter that does not exist in the data — and threw while rendering the first flagged review, so the queue was unusable the moment it had anything in it. It now shows the reason the review was reported and whether it is currently visible, which is what the hide/show control acts on; before, that control only ever went one way.
- **Polling a running execution no longer reports a false finish.** While a model solves, its last progress tick says "completed" a moment before the run actually returns, and that word was leaking into the answer — so a client polling in that window read a finished run with no result and reported a failure. The same fault was fixed on the solve endpoint after a live incident; its twin on the model-execution endpoint had kept the bug.
- **Opening a saved model shows the whole model.** The canvas framed itself once, before the model had loaded, so it sized the view to the single empty node that was there and magnified it to the maximum. A model arriving a moment later inherited that zoom and nothing corrected it: a twenty-variable model opened showing two boxes and a lot of empty space. It now frames what actually loaded, and no longer magnifies a nearly empty canvas.
- **The bell now rings when a solve finishes.** The notification a completed or failed model run should leave was written and then discarded with the worker's session, on every run since the feature existed. Failed runs had a second silencer: naming the model read a field the model does not have. And the panel itself never asked — it looked for an API key in browser storage, which a normal sign-in does not leave, so the bell stayed empty and silent no matter what had arrived. All three fixed: the notifications are stored, both kinds are sent, and the bell shows them.
- **The "Recent" tab fills up again.** Opening a model left no trace — nothing ever wrote that list — so it greeted every account with an empty state next to a Favourites tab that worked. Opening a model's page now records it, and opening it again moves it to the top instead of adding a second entry.
- **Author analytics count the visits they receive.** Views and impressions were recorded on every marketplace page and then thrown away when the request ended, so a listing with real traffic reported zeros to its author. Both are stored now, and a visit from a signed-in reader is again attributed to their organisation.
- **Author analytics count readers, not our own servers.** Once those events were stored, almost all of them turned out to be ours: the sitemap generator walks the whole catalogue every hour, and each walk banked one impression per listing — 97.8% of every impression on the reference install. The detail page also fetches its own data server-side to build its metadata, so each visit was counted twice, once without a country or an organisation. Neither is a reader, and neither is counted now.
- **Solve analytics answer in a fifth of a second instead of sixteen.** The screen aggregates six columns, but the query loaded whole execution rows — and an execution carries its problem and solution, so counting statuses pulled 96 MB across the wire on the reference install. Same figures, 70× faster, and no more staring at a skeleton wondering whether the page is broken.
- **A solve you start from the studio tells you when it finishes.** Only runs of a marketplace model left a notification; every other path — including the studio, where most solves start, and multi-objective runs — showed its toast and left the bell empty. They all report through the same writer now.
- **Shadow prices are the ones your model actually has.** On the default solver, a constraint's shadow price could come back as zero — "relaxing this limit is worth nothing" — when it was worth a great deal, and the figure was presented as exact. The cause was a presolving setting that let the solver answer the question without ever solving the underlying linear program, leaving nothing to read the prices from. On the reference example every price was zero where the true answer prices the optimum exactly; now they do. The same applied to the approximate prices shown for models with whole-number decisions.
- **Watching a solve no longer ties up a database connection for as long as it runs.** The live-progress panel held one connection, and an open transaction, from the moment it opened until the run ended — so a handful of people watching the same long solve could use up the server's connections and stall everyone else, with the database otherwise idle. It now reads the run's state once per update and hands the connection straight back.
- **The marketplace category filter covers the catalogue.** It listed only the categories of the models on screen, so page two offered a different set and most of the catalogue could not be filtered by category at all.
- **A review now reaches the author.** Adopting someone's model notified them; reviewing it did not, though the notification type had been there all along.
- **Confirmation dialogs speak your language.** Every dialog in the app rendered "Accept" and "Cancel" in English under a translated message, in all five locales — as did the enabled/disabled badge on a trigger, which built its past tense by adding a "d" to the verb ("Activard" in Spanish).
- **Workspace tables fit on a phone.** They pushed the whole page ~120px wider than the screen instead of scrolling inside their own frame.
- **The German homepage headline stays inside the page.** It also spelled the compound wrong.
- **Two leftovers from the removed billing layer.** The admin model list declared a "Cost" column with nothing behind it, which shifted every row one column left and left Actions empty; the admin executions page kept a credits tile with no content, rendering an icon in an empty card.
- **A public profile stops linking to models that are gone.** The reviews listed on someone's profile each link to the model reviewed, and a withdrawn one was rendered as "Unknown Model" with the dead link still attached. Those rows now drop out entirely.
- **Escape cancels a model rename instead of saving it.** Pressing Escape while editing the name in the studio header committed the typed text to the server — the opposite of what it promises. Leaving the field empty no longer blanks it on screen either; it restores the name the model actually has.
- **An execution page finishes on its own.** Opening a run that was still solving — exactly what the list's "View" button offers on a pending row — left the page frozen on "pending" until you thought to refresh by hand. It now follows the run to its end.
- **The execution list can filter by every status it displays.** Cancelled and timed-out runs appeared in the table with no way to filter for them; the status names in the filter, the detail page and the analytics donut all read in your language now, rather than as the raw English value.
- **Smaller wording leftovers.** The version diff printed an untranslated duplicate line for a changed objective ("objective objective"); the execution comparison and the admin platform breadcrumb were part English; and "Member since" gave the month in English on every profile.
- **The automatic analysis of a solve reads in your language.** Its findings were written server-side in English and shown as-is under a translated heading. Each one now carries an identifier the interface renders in your locale, numbers and percentages included; the English text stays on the API and MCP responses, which is where it belongs.
- **The printable report stays printable on a real model.** It listed every constraint with its full expression, so a routing model with tens of thousands of rows — expressions running to thousands of characters each — produced a document hundreds of thousands of pixels tall. Constraints are now capped and long expressions trimmed, as the variables table already was, and the report says what it left out.
- **An execution page names its model and its solver.** Both showed "—": the detail endpoint never resolved the model name the list resolves, and it did not serve the solver at all — the screen was showing a hardcoded default. The report generated from that page inherited both blanks.
- **Signing in takes you where you were going.** Opening a protected page while signed out sent you to the login screen and then, once in, to the dashboard — never to the page you had asked for. The destination now travels with you, and only ever as a path on this site.
- **Emails arrive in the language you signed up in.** The welcome sequence had been translated into seventeen languages for months and every message went out in English, because nothing recorded a language when the account was created. Signing up now remembers it, and the verification and password-reset emails follow it too.
- **The "add a logo" step goes to the listing that needs one.** It linked back to the page the checklist itself is on, leaving you to work out which of your listings it meant.
- **Two things that overflowed a phone screen.** The MCP badge on the homepage could not wrap, and the toast stack sized itself wider than the viewport; both dragged the whole page into horizontal scroll.
- **Notifications read in your language.** The bell and its pop-up toast showed the English sentence the server had stored — "Execution Completed", "Model adopted" — under a fully translated panel. They are now written from what happened, in your locale, with the objective value in your notation. Anything the interface has no wording for still shows exactly what the server said, rather than nothing.
- **Sign-in, verification, password reset and invitations explain themselves in your language.** All four printed the API's English error text. Each failure now travels with a name the interface translates — including how many minutes a locked account has left — and the English text is still sent, unchanged, for API clients.
- **Admin feature analytics is translated.** The filters, tiles, chart, adoption table, funnel, country chart and event log were all in English under a translated heading, and event types read as their raw wire names ("Solver Solve", "Marketplace Activate"). The funnel also counted "1 users".
- **The what-if analysis counts as it goes.** A batch of scenarios can run for minutes and showed one unchanging sentence for all of it — indistinguishable from a hang. It now reports "8 of 20 solved" while it works.
- **A deployment can no longer refuse a live-progress socket from its own interface.** The origin allow-list did not implicitly include the address the app is served from, so a misconfigured list silently killed live solve progress: the handshake is refused before the upgrade, so the browser sees a bare 403 and the panel falls back to polling while the text still promises live updates.
- **One public profile per author.** An organization had two: the marketplace author page and a second, separately written one that counted different things, so the same author read differently depending on which link you followed. The older route now leads to the canonical page, and "preview my public profile" stops opening a 404 — it was addressing the profile by slug where the page expects an id.
- **Favourite a model from its own page.** The control only existed on the cards in the lists, so marking a model you were reading meant going back to a list and finding it again.
- **Favourites and Recently opened stop offering pages that are gone.** Both listed a model by the existence of its listing row, which was the same thing as "it is on the marketplace" only while withdrawing deleted that row. A withdrawn or unlisted model now drops off both lists and comes back if it is published again — the favourite itself is never lost.
- **Author analytics count visitors as visitors.** The "where your visitors are" breakdown was built from every recorded event, and impressions outnumber visits by roughly thirty to one, so the countries added up to far more than the visit total shown beside them.
- **The audit log distinguishes publishing from withdrawing.** Both were recorded as a generic model edit, so "when did this leave the marketplace, and who took it off?" had no answer in the log.
- **The author checklist links somewhere.** All three steps pointed at pages that either never existed or did not hold what the step asks for, so following the checklist meant hitting a 404 twice. The steps were also never rendered anywhere; they are now, and each one links to the page that completes it.
- **The profile stops sending you to support for the badge.** It said to contact support to request verification, which had not been the way to get it — and is certainly not now that the request button sits directly below that sentence.
- **The contact form works while you are signed in.** On the public pages the server identifies you for the sole purpose of attaching your account to what you send — and that identification came back unusable, so the submission failed outright. Signing out and sending was the only way through.
- **Changing an API rate limit in the admin panel now reaches the organisations already signed up.** The two rate limits are kept on the organisation, copied when it is created, so editing the setting changed what new organisations would get and nothing about the existing ones. A limit set deliberately for one organisation still overrides the instance-wide value.
- **Creating a scheduled run always failed with "Schedule limit reached (0)".** Zero means unlimited everywhere else since capacity limits became the operator's to set, but this check read it as "allow none", so cron scheduling was unusable out of the box.
- **The hour between scheduled runs is now yours to set.** A schedule could not fire more often than hourly, whatever the hardware underneath — the last inherited capacity ceiling left in the code. It is a setting now, and 0 removes the floor.
- **Hexaly's configurable time limit now applies.** The setting has always been in the panel, and the solver ignored it in favour of a fixed 300 seconds — so on a solver that searches until told to stop, the one control over when it stops did nothing.

- **"Explain this model" and the version-diff explanation answer in your language.** Both were sent without the header that tells the server what you are reading in, so they came back in English however the app was set — while every other explanation honoured the locale.
- **A model written in JModel arrives in the list with a name.** The assistant already titled the models it wrote, but a source typed into the JModel lens stayed "Untitled Model" until you renamed it by hand — so a studio full of DSL models read as a column of identical rows. The project now takes the compiled model's name, and only while it is still untitled: a name you chose is never overwritten.
- **The multi-objective importer opens on your models**, not on the pre-fusion builder documents — which are empty for almost everyone, so the panel greeted you with "no builder documents found" while your models sat one tab over.
- **A marketplace model's success rate is a number again.** Nothing had written it since the marketplace and the studio became one entity: each solve bumped the run counter and stopped there, so every listing showed a dash where its reliability should be — beside a model with fourteen recorded runs. Failed runs now count too, which is what the rate needs to mean anything, and models published before the fix read 100% because a success was the only outcome the old counter recorded.
- **A model with no write-up shows its description instead of five empty tabs.** Overview, Features, How it Works, Example I/O and Changelog were rendered whether or not the publisher had filled them in, so a reader clicked through five panels of "no content added" to reach the description underneath. Only sections with content appear now.
- **The AI solution explanation no longer contradicts the analysis printed above it.** It was given only the LP-relaxation sensitivity, which prices a binding integer constraint at zero, so it reported a resource the solution had used right up to its limit as having spare capacity — while the exact analysis on the same page marked that row binding. The explanation now reads the exact, solution-based analysis for what binds, and treats shadow prices as approximate pricing rather than evidence.
- **Browsing quickly no longer signs you out.** The reverse proxy counted the session check the app makes on every page against the same ten-per-minute budget as login attempts, so after about ten pages you were thrown back to the sign-in screen — which was itself rate-limited, leaving you locked out of your own account until the minute elapsed. Session upkeep now runs on the general API budget; login, signup and password reset keep their own. The app also stops treating a throttled or failed session check as proof that you are signed out.
- **The platform admin console no longer shows up in every account's sidebar** — the menu was gated on owning an organisation, which everyone who signs up does, rather than on being a platform administrator. The pages themselves were never reachable: the server refused them and the app returned you to the studio.
- **A rate limit of 0 blocked every request** instead of allowing them all, so an administrator setting 0 to mean "no limit" would have locked their instance out.
- **The JModel grounding budget applied inconsistently** — two of its three checks read the built-in constant instead of the configured value.
- **The health check no longer freezes the server for 100 ms per call** — it sampled CPU usage in a way that sleeps mid-request, on the most-polled endpoint there is.
- **Viewing the canvas no longer counts as changing the model** — opening the canvas sub-lens locked the JModel editor read-only behind a "changed elsewhere" warning that was untrue.
- **A page reload no longer disarms the JModel stale lock** — a rehydrated source came back editable, so one keystroke could recompile an old source over a model last edited elsewhere.
- **The MCP discovery document advertised 26 tools** after the analysis tools landed. It is now generated from the server's own list and pinned by a test.
- **"Derive draft" recovers two constraint shapes it used to decline** — same-shape scalar constraints over one family, and per-constraint constant coefficients.
- **The grouped solution view is windowed rather than truncated** — a 7,200-variable solution renders in ~180 ms with everything reachable by scrolling, instead of capping at 500 values behind a "show all" that froze the page.

### Security

- **A request can no longer choose the address it is rate-limited by.** Every per-IP limit — the anonymous one, login attempts, sign-up, the contact form — plus the address written to the audit log, read the first entry of `X-Forwarded-For`. Proxies *append* to that header, so the first entry is whatever the caller wrote there: sending a different one per request handed out a fresh allowance each time, which mattered most on the limit that throttles password attempts. The server now takes the address from a header its own proxy overwrites, and treats `X-Forwarded-For` as a last resort for deployments that have neither.
- **Refusing a solver no longer says which ones the server has.** Asking for a solver that does not exist and asking for one the server carries but cannot license produced different messages, so trying names revealed the commercial solvers a deployment holds — the solver list itself already hides them. Both now refuse identically; the real reason stays in the server log.
- **Next.js patched to 16.2.11**, closing seven advisories present in 16.2.9: SSRF via rewrites and via Server Actions, a middleware bypass in App Router, unauthenticated disclosure of internal Server Function endpoints, plus denial-of-service and cache-confusion issues.

---

## [3.1.0] - 2026-07-20

The analysis workbench: the post-solve page answers what the model decided and what
constrains it, and the JModel lens gains mathematical notation, AI generation and
recovery from flat models.

### Added

- **Structured solution view** — an assignment or routing solution used to render as a wall of `assign_v3_o107 = 1` rows because the flat solver output had thrown away the index structure. Variables now keep their family and indices end to end, and the execution page leads with a family → index grouping answering "what did the model decide?".
- **Exact, solution-based analysis** — a new Analysis section leads with facts that are exact for the integer solution and solver-agnostic: which constraints are binding, each constraint's slack and utilization, and which objective terms drive the value. LP-relaxation shadow prices are demoted to a collapsed "approximate" section.
- **The model as mathematical notation** — the JModel editor renders the source as symbolic math in a live pane, keeping sums and ∀-quantified families symbolic instead of flattening them into thousands of rows. No AI involved: it is a pure function of the parsed model.
- **Generate a JModel with AI, from a description or a screenshot** — a source is returned only when it verifiably compiles, because the compiler is the oracle. Screenshots and PDFs are read directly as vision input, so a photo of a formulation becomes editable JModel.
- **Derive a JModel draft from a flat model** — a canvas-built or imported model has no source, so the lens reconstructs a compact indexed one. Honest by construction: the draft is offered only when it recompiles to an equivalent problem, and declines clearly otherwise.
- **Per-model run history on the Solve tab**, listing the open project's executions.
- **Public documentation for the analysis workbench** — a new "Analyzing Results" page, plus updates to the JModel DSL and solution pages.

### Changed

- **Honest post-solve summary replaces the convergence chart** — the live gap chart was a flat line for essentially every real model, since solvers find a near-optimal incumbent immediately and then spend the run proving optimality. The page now states the outcome plainly ("proven optimal at the root node", "time limit — gap X%") with the final metrics.
- **The variable-values chart collapses identical bars** — dozens of bars all at 1.0 carry no information; the chart aggregates them and keeps the real chart when magnitudes vary.
- **The studio results drawer links out instead of cramming** the whole variable table and sensitivity analysis into a side sheet.
- **"Solve all" shows why it is busy** — compiling a large model server-side takes tens of seconds, during which the button was disabled with no explanation.
- **"Derive draft" recovers multi-family constraints and small models** — a 150×150 model (22,600 variables) de-grounds to a compact JModel in about 3 seconds.

### Fixed

- **The AI solution explainer no longer fails on large solves** — it embedded the full model and solution, so a 10,000-variable solve produced a prompt the API rejected. Each block is now bounded, keeping the objective exact.
- **A cancelled solve no longer leaves the "Solving…" pill spinning** when the cancel came from another tab or device.
- **The JSON model editor no longer crashes the studio page** — and no longer silently drops a variable added just before the crash, since the crash aborted the pending autosave.
- **Viewing the canvas no longer locks the JModel source read-only.**
- **The JModel lens explains why solve is blocked** after deselecting a dataset, instead of greying out the controls with no reason.
- **Marketplace and template executions carry the grouped-solution structure** — they were the one entry point that never annotated it, so their result page fell back to the flat table.
- **The exact-analysis endpoint no longer runs on the event loop**, where it stalled every in-flight request while re-parsing thousands of constraints.
- **"Generate with AI" survives an unexpected code-fence label, a text-less model reply, and picking more files than the attachment limit** (which used to drop the extras silently).
- **Solution explanations keep the top decisions** — the bounded prompt now samples the largest values by magnitude, as documented, instead of the first 200 in insertion order.
- **One AI-cost ledger per user, guaranteed** — two concurrent first generations could race and create duplicates. Enforced by a unique index.
- **MCP usage analytics survive a library upgrade** — the tool-call counter wrapped a private dispatch method and now degrades to "no analytics" instead of breaking every tool call.
- **Startup settings self-heal is race-safe** — booting several API workers at once made three of four fail on a primary-key conflict.
- **Switching a dataset in the JModel lens compiles once**, not twice.

---

## [3.0.0] - 2026-07-17

**The "Model, Analyze & Solve" release** — the repo's first tagged version. The model
becomes the platform's protagonist: one versioned **ModelProject** workspace (canvas, AI
assistant, JSON editor and JModel DSL as lenses over a single canonical model), git-style
commits, datasets and scenarios, live async solving, a fork-first collaborative
marketplace fused into the same entity, grounded AI explainers, and a 26-tool MCP surface
for agents. Money and credits are fully retired ([ADR-008](ARCHITECTURE/08-decisions/ADR-008-remove-monetization-and-credits.md)) —
fair use is rate limits plus solve caps.

### Added

- **"Model, Analyze & Solve" workspace and the first-class `ModelProject`** ([ADR-006](ARCHITECTURE/08-decisions/ADR-006-model-project-unification.md)) — one model built, analyzed and solved across Build · Analyze · Solve tabs, with git-style versioning, autosave and live model stats. MCP grows 19 → 26 tools.
- **JModel DSL editor** — a declarative modeling language (sets, params, indexed variable and constraint families, `sum{}`, filters) as a fourth lens. A 200×14 assignment model is about 12 lines instead of thousands of canvas nodes. Off by default behind a feature flag.
- **Scenarios: one model, many named datasets** — a JModel can declare its sets and params without values and fill them from a named dataset ("Q3 forecast", "+20% demand"), with a dataset editor, a table view, file import (AMPL `.dat`, CSV, JSON), live validation against the model's declarations, and side-by-side comparison of N scenarios in one click.
- **JModel language features** — tuple sets for sparse routing-style models, integer ranges (`1..96`), set operators (`union`, `diff`, `cross`), quadratic terms compiling to QP/MIQP, and compile-time conditional expressions.
- **AI Assistant lens** — build a model by chatting in the studio and refine it incrementally, with RAG grounding, file attachments, and generation that survives switching tabs.
- **Explain a model and a version diff with AI** — Python computes the facts, the model only narrates them.
- **Infeasibility explainer** — an infeasible solve computes a minimal conflicting set (IIS) solver-agnostically and explains it in plain language.
- **Solution explainer and sensitivity analysis** — per-variable reduced costs alongside shadow prices, with a grounded explanation of the result.
- **Bring your own Anthropic key** — an organization can run every AI feature on its own account. The key is encrypted at rest and never returned or logged.
- **Agents can author models end-to-end over MCP** — an external agent can write a versioned model, not just create, commit and solve it. Solve tools accept a compact response that omits near-zero variables.
- **Import and export across every model surface** — MPS, LP, CIP, SOL, CSV and JSON; every solve records its provenance.
- **Editor lens** — edit the model as JSON text; valid edits reflect on the canvas and autosave, invalid JSON blocks solve and commit.
- **Archive, restore and permanently delete models**, with an org-wide model list, creator attribution and bulk cleanup.
- **RAG grounding for the assistant** — Qdrant plus local sentence-transformers, including a worked-example formulation per template and an optional reranker. All local: no data leaves the box.
- **Modular monolith foundation and the solver domain** — `app/domains/` with import-linter enforcing the boundaries, the solver extracted as the first bounded context (ADR-004), and a `SolverAdapter` Protocol with capabilities and a registry keeping SCIP inside its adapter.
- **Templates and generators** — 102 templates across 34 unified YAML files and 27 problem generators, including a multi-depot pickup-and-delivery generator with time windows.
- **Read-only organization overview for admins**, and 24 monitoring alert rules with email delivery.

### Changed

- **One model entity: the marketplace fused into the studio** — the split between catalog models, activated models and studio projects is gone. A listing is a facet of a ModelProject, and using a marketplace model means forking it into your studio. Old marketplace and model ids keep resolving.
- **"Sellers" are now authors** — with money gone, the platform speaks of authors who publish and share models, measured by adoption. Author profiles moved to `/marketplace/authors/{org}`, with the old paths redirecting.
- **Every solve rides one async pipeline** ([ADR-007](ARCHITECTURE/08-decisions/ADR-007-async-only-executions.md)) — `/solve`, templates, imports, project solves and multi-objective all execute through it, each keeping its exact synchronous contract and degrading to `202 + task_id` when a solve outlives the wait budget. No more solves dying at proxy timeouts.
- **`?wait=true` on the async solve** returns the classic synchronous result directly, for ERP and MCP callers who just want the answer.
- **Execution and usage limits relaxed for self-hosting** — solve time cap 1 h → 24 h, request body 1 MB → 50 MB, quotas and AI budget loosened. Auth rate limits and the login lockout unchanged.
- **All platform timestamps are timezone-aware UTC** — every stored column is `timestamptz` and API responses carry an explicit offset.
- **Variable views hide zero values by default** — a large solution is mostly zeros, which buried the variables carrying the answer. Each view has a toggle and a shown/total count, so nothing is hidden silently.
- **Terms and Privacy rewritten for the open-source model** (five locales): hosted jaot.io is free, self-hosting is Apache 2.0.
- **Solver upgraded to SCIP 10.0.2**, and dependencies swept to latest stable.

### Removed

- **The paid marketplace and the entire credit system** ([ADR-008](ARCHITECTURE/08-decisions/ADR-008-remove-monetization-and-credits.md)) — billing, invoices, seller earnings, withdrawals, featured placements and credits are gone. Every solve and assistant message is free; fair use is enforced by rate limits, a daily solve quota, per-solve caps and a monthly budget for the AI assistant.
- **The legacy "activate" flow and the separate organization-model entity** — replaced by forking a listing into your studio.

### Fixed

- **A finishing async solve could briefly report a false "Solve failed"** — the status endpoint could return `completed` with no result payload during the final progress tick, which every consumer could hit.
- **Large models could not be solved** — the expression-length cap and the free-plan variable limit both rejected big imported models before they reached the solver.
- **A burst of large solves froze the whole API** — the async-solve and validate handlers did CPU-bound work on the event loop.
- **Large solves died with an opaque 500** — the expression parser rebuilt its variable-name set for every expression, making a 100,000-constraint model cost minutes of CPU. Routing a 200×200 scenario went from over two minutes to 2.8 seconds.
- **Times were shown one timezone off** — API timestamps were parsed as local time, so every displayed date sat hours in the past.
- **Execution history could show another organization's model name** — the name lookup is now organization-scoped.
- **655 broken translations repaired** — missing Spanish tildes, a corrupted Catalan block, an accent-less French batch, and German words whose umlauts had been truncated.
- **A pre-merge review fixed 15 further defects**, including two solve routes missing the maintenance gate, unlocked read-then-write on cancel (a user cancel racing the worker could discard a computed solution), and a compiler rejecting valid models over floating-point residues.
- **The announcement banner meets WCAG AA contrast**, and the printable execution report is honest about being HTML rather than a PDF.
- **Importing a large model no longer freezes the browser** — a model past the canvas scale cap hydrates directly from JSON.
- **Durable solve sessions** — a running solve survives reload, a duplicated tab, another device or power loss.

---

## [2.8.0] - 2026-02-19

Invoices, SLA and health monitoring.

### Added

- **Invoice system** — automatic invoice generation for subscriptions and credit top-ups; `Invoice` model with line items (JSON), totals, tax, Stripe refs; HTML rendering for print-to-PDF; `GET /billing/invoices`, `GET /billing/invoices/{id}`, `GET /billing/invoices/{id}/html`; 35 tests.
- **SLA document** — `docs/operations/SLA.md` with uptime targets (99.0%–99.95%), service credits, incident response times, rate limits, data retention, support tiers.
- **Health status endpoint** — `GET /api/v2/health/status` with component checks (database connectivity + latency, SCIP solver, memory, disk); returns healthy/degraded/down status for SLA monitoring.
- **Alembic migration** — `invoices` table with indexes on `invoice_number` and `organization_id`.

---

## [2.7.0] - 2026-02-19

Billing, templates, deployment and testing.

### Added

- **Stripe billing integration** — subscription checkout, credit top-up purchases, webhook processing, billing portal; `app/services/stripe_service.py`, `app/api/v2/billing.py`; Organization model extended with `stripe_customer_id` and `stripe_subscription_id`.
- **4 new model templates** — Employee Scheduling (shift coverage, unavailability, min/max hours), Vehicle Routing / CVRP (MTZ subtour elimination, capacity constraints), Portfolio Optimization (linear Markowitz with cardinality and sector constraints), Bin Packing (symmetry breaking, capacity constraints).
- **Public credit calculator** — `POST /api/v2/credits/calculator` (no auth required); estimates credits based on problem complexity with cost-by-plan breakdown.
- **Production deployment config** — `docker-compose.prod.yml` with production server tuning, Caddy TLS, json-file logging, `.env.production` template.
- **91 new backend tests** — `test_template_engine.py` (46 tests: all generators, edge cases, sanitization), `test_billing.py` (24 tests: Stripe service, endpoints, webhooks), `test_credit_calculator.py` (21 tests: formula, validation, edge cases).
- **Onboarding email sequence** — 5-email drip campaign (Day 0, 1, 3, 7, 14); pluggable email service with console/SMTP backends; Celery tasks with retry; triggered on signup.
- **Email service abstraction** — `app/services/email_service.py` with `ConsoleBackend` (dev) and `SMTPBackend` (prod).
- **PostgreSQL test infrastructure** — tests run against real PostgreSQL (`jaot_test` database); 23 PG-specific tests (schema, constraints, JSON, Alembic, Stripe).
- **Alembic migrations** — full infrastructure, initial migration for all tables, upgrade/downgrade tested.
- **Python SDK** — initial `JAOT` client package (internal, not published); `sdk/` package with solve (template + raw), model catalog, credits, error handling with retries; 33 tests.

### Changed

- Dockerfile healthcheck URL fixed from `/api/v1/health` to `/api/v2/health`.
- Landing-page pricing corrected to match platform settings (Free: 50 credits, Starter: €19/600 credits, Pro: €49/2,500 credits, Business: €149/20,000 credits).
- `stripe>=8.0.0` and `alembic>=1.18.0` added to `requirements.txt`.
- Stripe and email env vars added to `app/config.py` and `.env.example`.
- Billing webhook and credit calculator added to public endpoints in auth middleware.
- `seed_models.py` updated to feature the new templates in the marketplace.
- `app/db/base.py` refactored: lazy import of `SessionLocal` in `get_db()`.

### Fixed

- Landing-page plan data inconsistency (was showing €99/10K for Pro instead of €79/5K).

---

## [2.6.0] - 2025-12-15

### Notifications + Documentation

### Added

- **Notification system** — in-app notifications for execution events (job queued, completed, failed); `Notification` model with read/unread state; REST endpoints at `/api/v2/notifications`.
- **Full developer documentation** — QUICKSTART, CONTRIBUTING, SOLVER internals, API reference (all endpoints with JSON examples), AUTHENTICATION, WEBSOCKETS, ADRs for SCIP, RabbitMQ/Celery, and multi-tenancy.

### Changed

- Documentation restructured from flat files into `docs/getting-started/`, `docs/api/`, `docs/development/`, `docs/ARCHITECTURE/decisions/`, `docs/product/`.
- Roadmap switched from version-based to milestone-based format.
- README rewritten as a concise landing page with a 3-line quickstart.

---

## [2.5.0] - 2025-12-11

### Refactoring — Modular Architecture

A multi-phase internal refactor to improve maintainability without changing external behaviour.

### Changed

- **Solutions → Models rename** — all internal and external references updated (backend, frontend, DB schema, Celery tasks, tests).
- **Modular routers** — `models.py` (2,000+ lines) split into focused sub-modules under `app/api/v2/routes/models/`.
- **Modular admin** — `admin.py` split into a modular structure under `app/api/v2/routes/admin/`.
- **Modular profiles** — `profiles.py` extracted into `app/api/v2/routes/profiles/`.
- **Shared schemas** — common Pydantic schemas extracted into `app/schemas/` to eliminate duplication across `auth.py`, `keys.py`, and other routes.
- **Shared utilities** — `app/utils/` now contains `id_generator`, `pagination`, `datetime_helpers`, `validators`, `slug`.
- Base currency changed from USD to EUR.
- All pytest deprecation warnings resolved.

### Fixed

- `init_db.py` updated to include all models (`ModelReview`, `UserFavorite`, `RecentModel`).
- Admin endpoints no longer matched by public path patterns (auth bypass bug).
- Sidebar UX and public profile endpoints.

---

## [2.1.0] - 2025-12-09

### Async Execution + Marketplace

### Added

- **Async execution** — jobs submitted to a RabbitMQ queue, processed by Celery workers.
- **WebSockets** — real-time execution monitoring; convergence-graph events streamed to the frontend.
- **Publish to marketplace** — model authors can publish solutions from the UI.
- **Marketplace profiles and reviews** — author public profiles, star ratings, review text.
- **Verification system** — badge management and organization verification.
- **Favorites** — users can bookmark models; `UserFavorite` and `RecentModel` tracking.
- **Execution validation** — input-payload validation before job submission.
- **Cancel / rerun** — cancel queued executions; rerun with the same payload.
- **Solutions management page** in the admin dashboard.

### Changed

- Frontend icons migrated from emoji to Lucide React.
- `/settings` renamed to `/workspace`.

### Fixed

- Hydration error in Next.js SSR.
- Default `Code` icon for custom solutions without a category.
- SolverService used in Celery tasks (was incorrectly using `UniversalSolver`).
- Re-activation of already-activated solutions prevented.

---

## [2.0.0] - 2025-12-09

### Major Release — Complete V2 Architecture

Full rewrite of the platform. The plugin-based system was replaced by a universal solver architecture.

### Added

- **Universal SCIP solver** — single `/api/v2/solve` endpoint for all LP/MIP problems.
- **Model Catalog** — browse and activate pre-built optimization solutions.
- **My Models** — per-organization model activation and management.
- **Execution history** — full audit trail with timing, status, and credit usage.
- **Credits system v2** — multi-currency (EUR, USD, GBP, CHF), earned credits, scheduled withdrawals.
- **Withdrawal system** — request and schedule credit withdrawals.
- **Modern React frontend** — Next.js 15, TypeScript, Tailwind CSS, shadcn/ui components.
- **Admin dashboard** — comprehensive organization, user, model, and credit management.
- **API v2** — complete REST API at `/api/v2/` with OpenAPI docs.
- **Health & metrics** — `/api/v2/health` endpoint with system metrics.
- **Docker Compose** — multi-service orchestration (API, Celery, PostgreSQL, RabbitMQ, Ollama, frontend).
- **Pagination** — all list endpoints return `PaginatedResponse[T]`.
- **Rate limiting** — per-plan rate limits on the solve endpoint.
- **Multi-tenant auth** — SHA-256 hashed API keys; auth always enabled on all endpoints.

### Removed

- Plugin system.
- AI Builder (returned later as the AI Model Builder).
- Wizard (replaced by model templates).
- API v1.
- Legacy HTML/JS/CSS dashboard.
- Static frontend.

### Changed

- PostgreSQL as the exclusive database (SQLite removed from the production path).
- Authentication simplified to API key only (no session cookies).
- Docker setup consolidated into a single `docker-compose.yml`.

---

## [1.5.0] - 2025-11-27

### GenAI Factory + Sandbox

### Added

- **GenAI Factory** — AI-powered model generation, migrated to a local Ollama backend.
- **Secure sandbox execution** — process isolation and resource limits for user-submitted code.
- **Wizard v2** — variable-based JSON generation for model configuration.
- **Admin metrics dashboard** — builder stats and enhanced user management.
- **Admin filtering** — filter users and organizations in the admin panel.
- **Organization deletion** — admin can delete organizations and their data.
- **Credit tracking** — admin user tracked in credit-addition events.

---

## [1.4.0] - 2025-11-25

### Pagination + Admin Improvements

### Added

- Pagination on API keys, usage history, and admin activity endpoints.
- Loading indicators for dashboard actions.
- Shared utilities for API, UI, and pagination across frontend components.

### Changed

- Admin and dashboard scripts refactored to use shared utilities.
- Common UI component styles extracted into `vintage-theme.css`.

---

## [1.3.0] - 2025-11-23

### Admin Dashboard Redesign

### Added

- Comprehensive admin dashboard with vintage-theme styling.
- User management: view, suspend, delete users.
- Organization management: view credits, usage, API keys.

### Changed

- GenAI Builder migrated from Claude/GPT to a local Ollama backend (no external API costs).

---

## [1.2.0] - 2025-11-19

### GenAI Factory MVP

### Added

- GenAI Factory MVP: generate optimization models from natural language using Claude Sonnet + GPT fallback.
- Database models for GenAI Factory (`GeneratedModel`, `GenerationRequest`).
- Type-safety improvements in the credits service.

---

## [1.1.0] - 2025-11-18

### Analytics + Vintage Theme

### Added

- Time-series analytics: credit usage over time, execution trends.
- Granular analytics: problem-type breakdowns, constraint-complexity distribution.
- Usage analytics dashboard in the frontend.
- End-to-end auth journey tests for the solve endpoint.
- Comprehensive test suite for the logistics module.

### Changed

- UI redesigned with a vintage/retro theme.
- Real auth middleware used in admin tests (replaced mocks).

---

## [1.0.0] - 2025-11-13

### Initial Release

- Plugin-based optimization system with a PySCIPOpt backend.
- Multi-tenant architecture with organization scoping.
- Credit system with Free/Pro/Enterprise plans.
- AI Builder for plugin generation.
- Admin dashboard (HTML/JS).
- API key authentication.
- PostgreSQL database.
- Docker Compose setup.
- Comprehensive test suite and load-testing infrastructure.

---

## Notes

- v1.x used a plugin architecture that has been fully replaced in v2.
- A fresh database is recommended when upgrading from v1 to v2 (the schema is not compatible).
- Dates reflect when each change landed on the main line of development; semantic-version
  tags in the predecessor repository were in some cases applied retroactively and are not
  used as the date of record here.
- Only 3.0.0 onwards is tagged in this repository — it is the first release published
  here — so the comparison links below start there.

[Unreleased]: https://github.com/avallavall/jaot/compare/v3.11.2...HEAD
[3.11.2]: https://github.com/avallavall/jaot/compare/v3.11.1...v3.11.2
[3.11.1]: https://github.com/avallavall/jaot/compare/v3.11.0...v3.11.1
[3.11.0]: https://github.com/avallavall/jaot/compare/v3.10.0...v3.11.0
[3.10.0]: https://github.com/avallavall/jaot/compare/v3.9.0...v3.10.0
[3.9.0]: https://github.com/avallavall/jaot/compare/v3.8.0...v3.9.0
[3.8.0]: https://github.com/avallavall/jaot/compare/v3.7.0...v3.8.0
[3.7.0]: https://github.com/avallavall/jaot/compare/v3.6.0...v3.7.0
[3.6.0]: https://github.com/avallavall/jaot/compare/v3.5.0...v3.6.0
[3.5.0]: https://github.com/avallavall/jaot/compare/v3.4.1...v3.5.0
[3.4.1]: https://github.com/avallavall/jaot/compare/v3.4.0...v3.4.1
[3.4.0]: https://github.com/avallavall/jaot/compare/v3.3.0...v3.4.0
[3.3.0]: https://github.com/avallavall/jaot/compare/v3.2.0...v3.3.0
[3.2.0]: https://github.com/avallavall/jaot/compare/v3.1.0...v3.2.0
[3.1.0]: https://github.com/avallavall/jaot/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/avallavall/jaot/releases/tag/v3.0.0
