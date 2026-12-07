# Under the Hood: Frontend Technical Learning Guide

This guide explains **how Next.js 15 App Router, React Server Components (RSC), Client Components, HttpOnly Cookie Security, Edge Middleware, and Tailwind CSS glassmorphism work under the hood** in the SRKR Coding Club Frontend.

---

## 1. How Next.js 15 App Router Works Under the Hood

The App Router (`src/app`) uses a file-system based routing mechanism powered by React Server Components:

```
src/app/
├── layout.tsx              <-- Persistent Root Shell (Navbar + Footer + Global Theme)
├── loading.tsx             <-- Root Suspense & Route Transition Loader
├── not-found.tsx           <-- Custom 404 Not Found Page
├── forbidden.tsx / 403/    <-- Custom 403 Access Restriction Gate
├── error.tsx               <-- Global Error Boundary
├── page.tsx                <-- Home Page Dashboard (Server Component)
├── events/                 <-- Workshops & Hackathons Event Hub
├── hackathons/             <-- 48-Hour Build Sprint Hub
├── iconcoders/             <-- Premier Championship Arena
├── codequest/              <-- Daily Algorithmic Problem Solving Streak
├── profile/                <-- Real Database-Driven Member Profile
├── forms/
│   ├── page.tsx            <-- Live Forms Center Directory
│   └── [slug]/page.tsx     <-- Dynamic Form Submission Engine
└── admin/                  <-- Admin Control Room (Subtab Routed)
    ├── loading.tsx         <-- Admin Transition Loader
    ├── forms/page.tsx      <-- Forms Registry & Lifecycle Management
    ├── builder/page.tsx    <-- Dynamic Form Builder Canvas
    ├── users/page.tsx      <-- User Accounts & RBAC Management
    ├── flags/page.tsx      <-- Feature Flag Controls
    ├── audit-logs/page.tsx <-- Security & Mutation Trail Logs
    ├── data-health/page.tsx<-- Platform Data Integrity & Warnings
    └── csv-ingestion/page.tsx <-- Bulk Responses CSV Importer
```

### Server Components vs. Client Components Execution Flow

1. **React Server Components (RSC)**:
   - Pages without `'use client'` run **exclusively on the server**.
   - They query the backend (`http://localhost:8000/api`) during server-side rendering.
   - Zero JavaScript bundle weight for fetching logic is sent to the browser, maximizing initial page load speed and SEO performance.
2. **Client Components (`'use client'`)**:
   - Components requiring interactive state (`useState`, `useEffect`, event listeners) are marked with `'use client'`.
   - Next.js pre-renders HTML on the server and hydrates interactive event listeners in the browser.
3. **Reusable card showcases and in-place event details**:
   - Events, Hackathons, IconCoders, and CodeQuest use the shared card showcase for bounce-stack presentation. Their route pages remain Server Components and pass card content into the client-side animation component.
   - Only Events opens an in-place details dialog from its Details button. The dialog uses the shared stack and modal components; the event slug route and hackathon detail routes remain available for direct visits.

---

## 2. HttpOnly Cookie Authentication & Edge Middleware Under the Hood

### Backend-For-Frontend (BFF) Route Handlers
Raw JWT tokens are never stored in browser `localStorage`. Instead, Next.js API route handlers act as a security proxy:
- **`POST /api/auth/login`**: Receives user credentials, calls Django's `/api/auth/token/`, and sets `HttpOnly` session cookies (`srkrcc_access_token` and `srkrcc_refresh_token`).
- **`POST /api/auth/refresh`**: Reads the `HttpOnly` refresh cookie server-side, requests renewed tokens from Django, and updates the access cookie.
- **`POST /api/auth/logout`**: Expire and clear session cookies.
- **`GET /api/auth/me`**: Reads the access cookie server-side and forwards it in the `Authorization: Bearer` header to Django.

### Next.js Edge Middleware ([src/middleware.ts](file:///c:/Users/chall/OneDrive/Desktop/SRKRCC-Main_APPLICATION_FRONTEND/src/middleware.ts))
Runs at the network edge before requests reach the App Router:
1. Intercepts `/admin/*`, `/profile/*` and `/hackathons/[slug]/dashboard` (the `matcher` plus a regex check for the dashboard path).
2. Reads the `srkrcc_access_token` and `srkrcc_refresh_token` cookies.
3. If neither exists $\rightarrow$ Redirects to `/login?next=${pathname}`.
4. Role checks are **not** done here: admin pages are wrapped in `AdminGuard` (`src/app/admin/layout.tsx`), which calls `fetchAndSyncCurrentUser()` and only renders for `ADMIN` / `CLUB_LEAD`. The backend enforces every permission regardless.

---

## 3. Dynamic Data Fetching, Caching & Revalidation Under the Hood

* **`export const dynamic = 'force-dynamic'`**:
  - Instructs Next.js that the route relies on live backend data (`http://localhost:8000/api`), preventing build-time static prerendering failures when the database updates dynamically.
* **`fetchApi` Helper (`src/lib/api-client.ts`)**:
  - Sets `credentials: 'include'` so `HttpOnly` cookies are automatically sent with requests.
  - Implements connection timeouts with `AbortController` and graceful offline fallbacks.
  - Supports Next.js ISR options (`next: { revalidate: 60 }`), allowing public read queries (like `/events/`, `/hackathons/`, `/feature-flags/`, and `/announcements/`) to be cached in Next.js's data cache for 60 seconds while defaulting mutating methods (`POST`, `PUT`, `DELETE`) to `no-store`.
* **BFF Proxy Header Forwarding (`src/app/api/proxy/[...path]/route.ts`)**:
  - Forwards upstream `Cache-Control`, `ETag`, and `Last-Modified` headers from Django to the client.
  - Enables browser disk/memory caching and `stale-while-revalidate` for unauthenticated client reads.
* **Dynamic segments are ISR, not per-request (`generateStaticParams` returning `[]`)**:
  - In Next.js 15 a `[slug]`/`[code]` route without `generateStaticParams` renders on **every** request, even with `revalidate` set. On Vercel's Hobby plan that burned Active CPU on every hackathon, event, form and certificate page view.
  - Each dynamic segment therefore exports `generateStaticParams() { return []; }`, on its page or on a pass-through `layout.tsx` (e.g. `src/app/hackathons/[slug]/layout.tsx`, which covers every page under it). Nothing is built ahead of time; each path renders on first visit, is cached, and refreshes on the inherited `revalidate` (1h public, 10m admin). The build table shows these as `●`.
  - Client-component pages under these segments still fetch user-specific data in the browser, so only the shared shell is cached. A slug that 404s is also cached until the next revalidation.
  - Add the same export when creating a new dynamic segment, unless it truly needs per-request rendering.
* **One `/auth/me/` per page load (`src/lib/auth.ts`)**:
  - `fetchAndSyncCurrentUser()` and `fetchCurrentEmailVerification()` share one in-flight request and its 15-second reuse window. The verification banner reads its state from that answer; only forced checks (buttons, polling while blocked, refocus) make their own request.

---

## 4. HTTP Security Headers Under the Hood

Configured in [next.config.ts](file:///c:/Users/chall/OneDrive/Desktop/SRKRCC-Main_APPLICATION_FRONTEND/next.config.ts):
- **`X-Frame-Options: SAMEORIGIN`**: Prevents clickjacking by blocking iframe embedding on untrusted domains.
- **`X-Content-Type-Options: nosniff`**: Prevents browser MIME-type sniffing.
- **`Referrer-Policy: strict-origin-when-cross-origin`**: Controls referrer leakage across origins.
- **`Permissions-Policy: camera=(self), microphone=(), geolocation=()`**: Allows camera access on the same origin (for QR scanning features) while restricting unnecessary device APIs.

---

## 5. UI Design System & Tailwind CSS Glassmorphism

The application adheres to a dark-mode glassmorphism theme using CSS variables and Tailwind utilities:
- **`glass-panel`**: `bg-[#151722]/80 backdrop-blur-xl border border-slate-200 dark:border-slate-800`
- **`gradient-text`**: `bg-gradient-to-r from-[#FF7A00] via-[#FF9E00] to-[#8B2E3B] bg-clip-text text-transparent`
- **Accent Primary**: `#FF7A00` (SRKRCC Vibrant Orange)
- **Accent Maroon**: `#8B2E3B` (SRKR Institutional Maroon)
- **Background Dark**: `#0D0E15` (Deep Slate)

---

## 6. Student Profile Auto-Matching & Prefill Engine

When students open registration forms, the application automatically matches and pre-fills their verified credentials:

1. **Activation Heuristic**:
   - Auto-filling activates only when `form.enable_prefill !== false && !form.allow_multiple_responses` (single submission limit).
2. **Field Matching Engine (`matchUserDetailToField`)**:
   - Inspects `field.label`, `field.placeholder`, and `field.type` to map student details:
     - **Full Name**: `user.first_name` + `user.last_name` / `user.username`.
     - **Email Address**: `user.email`.
     - **Phone Number**: `user.phone_number` / `user.phone`.
     - **Roll / Registration Number**: `user.roll_number`.
     - **Branch & Department**: Matches option tokens (e.g. `CSE`, `ECE`, `IT`, `CSD`, `AIDS`) with `user.branch`.
     - **Year of Study**: Matches ordinal and numeric tokens (`1st / 1`, `2nd / 2`, `3rd / 3`, `4th / 4`) with `user.year`.
     - **Portfolio Links**: Maps GitHub and LinkedIn profile URLs.
3. **Session Freshness**:
   - The form page calls `/api/auth/me` on mount to fetch the latest student profile from PostgreSQL, merging it into `localStorage` and form state.
4. **Profile-Bound Fields (`field.profile_field`)** — explicit, server-authoritative auto-fill:
   - Admins add them from the **Profile Auto-fill** palette group in `FormBuilderTab` (`PROFILE_FIELD_PALETTE`); `useAdminData.handleAddFieldFromPalette(type, label, profileField)` stores the binding.
   - `src/app/forms/[slug]/page.tsx` renders them as a read-only "From your profile" row (value from `resolveProfileFieldValue`) instead of an input, and keeps `formData` in sync with the profile — including in edit mode — so client validation sees the value.
   - If a required one is blank on the profile, the submit button is replaced by an "Update Your Profile" prompt (only while the form is open).
   - The backend discards whatever is sent for these fields and writes the profile value itself, so this UI is a mirror, not the source of truth.

### One-click event registration

Events can skip the form page entirely: a form made only of profile-bound fields is "one-click".

   - **Admin:** `EventFormPanel` has a *Registration* choice (One-click or Custom form). One-click shows a checklist built from `PROFILE_FIELD_OPTIONS` (`src/lib/profileFields.ts`); name and email are always on. Saving sends `quick_registration_fields` and the backend builds and links the form. Choosing Custom form sends `registration_form` as before.
   - **Public:** when the API reports `is_quick_registration`, `EventCard` and the event page render `QuickRegisterButton` (through `EventRegisterButton`) (`src/components/events/`) instead of a link to `/forms/<slug>`. The button posts an empty answers list to `/forms/submissions/`; the server fills the profile details.
   - **States it handles:** signed out (goes to `/login?next=/events/<slug>`), already registered (`/forms/<slug>/my-response/`), a profile missing a chosen detail (`PROFILE_FIELD_MISSING`, with a link to `/profile`), and a closed or full event.

---

## 7. CodeQuest Admin Workspace

`/admin/codequest` follows the standard admin-route pattern: it is a thin route wrapper around
`components/admin/CodeQuestTab.tsx`, which owns interactive scheduling and review controls.
`/codequest/batch-schedule` is a force-dynamic route with a server metadata wrapper and a
client-side batch editor. Admins and Club Leads can schedule up to five complete problems in
one request, each with its own date. The backend keeps future problems out of public list and
detail responses until their scheduled local date; the batch form uses the protected backend
endpoint and reports date conflicts before any rows are created.
The public `/codequest` page owns the daily member experience and receives today's problem plus
previously published challenges, never future scheduled problems. The browser never calculates or
writes a member streak.

The single-problem schedule modal in `CodeQuestTab` (`Schedule a CodeQuest problem`) stretches to
the full overlay width (`w-full`) so its wide fields and two-column grid use the whole form
background. Both this form and the batch editor use the standard transparent field styling for the
Difficulty `<select>` (no custom background tint in either).

### CodeQuest public page: corner calendar + recent problems

The public page stays a Server Component that fetches `/codequest/` once (`Problem[]`, ordered
newest-first and filtered server-side to `scheduled_date <= today`) and passes the problems plus
the server-computed `today` ("today" is formatted in `Asia/Kolkata` via `src/lib/codequest.ts`,
matching the backend's `timezone.localdate()`) into a client component:

- `src/components/CodeQuestDaily.tsx` — owns the only interactive state: it fetches the signed-in
  member's submissions (`GET /codequest/submissions/`) on mount and again on tab refocus (via
  `subscribeToAuthResync`), and reduces them to a `Set` of solved `scheduled_date`s where
`Submission.is_correct === true`. It splits the content: today's challenge (if one exists) is
  rendered as its own prominent "Problem of the Day" panel (date pill + title on aligned rows,
   chips and tags stacked below, and a right-aligned action row whose button stays natural-width
   and truncates long platform names) showing just the calendar date (month, day, year — no
   weekday), and the day's previous problems are listed separately below it (defaulting to the
   latest 5, with a "Show all" toggle to reveal the full archive — each row showing its scheduled
   date without a weekday). The calendar is a smaller corner widget. The heavy `CardShowcase`/card
   view is intentionally not used here.
- `src/components/CodeQuestCalendar.tsx` — a presentational, compact month grid sized as a sidebar
  widget (sticky right column on desktop, centered `max-w-sm` on mobile). Scheduled markers come
  only from the API's `scheduled_date` values. Future dates are never published: the backend hides
  problems after the server's current local date, and in the calendar any date after `today` is
  rendered disabled (muted, struck through, non-interactive). Navigation is clamped so users can
  neither go beyond the current month nor before October 2026 (both month buttons disable at those
  bounds). Today's cell is ringed, the Problem-of-the-Day cell (today with a scheduled problem) is
  filled and starred, and solved dates keep an emerald check — the orange dot under scheduled dates
  remains the progress marker. Hovering or focusing a scheduled date shows a tooltip with the
  problem title, its difficulty chip, and the full date (tooltips wrap and cap their width so they
  never overflow a narrow viewport); clicking opens that problem's `external_url` in a new tab
  (the existing solve flow), or scrolls to the problems list when no link is set. Dates without a
  problem never navigate.

Solved status is never fabricated: it is derived only from an accepted
`Submission.is_correct` verdict (an admin/Club-Lead review, never the browser), it is only fetched
for authenticated users, and anonymous visitors see the page without ticks. A problem can be both
today's POTD and solved — the two indicators are independent.

---

## 8. Server Component (RSC) vs Client Component Rendering Rules

1. **No Event Handlers in Server Components**:
   - Server Components (`src/app/forms/page.tsx`, `src/app/events/page.tsx`, etc.) run during SSR without a browser JS runtime.
   - JSX elements in Server Components MUST NOT pass function props (e.g., `onError`, `onClick`, `onChange`).
2. **Safe Image URL Handling**:
   - Cover images support both external URLs (`https://...`) and Base64-encoded Data URLs (`data:image/...`).
   - Image URLs are sanitized to avoid duplicate protocol prefixes (`https://data:` $\rightarrow$ `data:`).

---

## 9. Hackathon Module (Teams, Rounds, Announcements)

Backend contract: `apps/hackathons` — see the backend repo's `docs/modules/hackathon.md`.

**API layer.** Every call goes through the typed wrappers in `src/lib/api/hackathons.ts` (`hackathonApi.*` for participants, `hackathonApi.admin.*` for organizers), built on `fetchApi`. Business-rule errors arrive as `{detail, code, field?}`; `apiErrorMessage(err)` picks the readable message and forms map `err.body.field` onto the matching input. Types live in `src/lib/types.ts` (`HackathonTeam`, `HackathonTeamInvite`, `ProblemStatement`, `ParticipantRound`, `MyTeamPayload`, `HackathonAnnouncement`, …).

**Look and feel.** The hackathon pages follow the landing page's design system, not the site default. `app/hackathons/layout.tsx` wraps every hackathon route in `.journey-type` (`globals.css`), which switches the text and headings from Poppins/Inter to the display face (Archivo) with the landing's tighter heading spacing. Colours use the theme tokens (`text-journey-text`, `text-journey-muted`, `text-journey-accent`, `bg-journey-surface`, `border-journey-text/10`) instead of hardcoded slate or `#FF7A00`, so they flip with light and dark mode and keep the deeper accent orange in light mode for contrast. Section headings (`PageSectionCard`) use a hairline accent dash, and the section tabs and status pills use the mono face, as the landing does. When adding to these pages use the tokens, not hardcoded colours. The participant dashboard gets the typography from the layout but still uses its own colour classes.

**Participant routes**

| Route | Rendering | Notes |
|---|---|---|
| `/login` | Client page | The navbar navigates here instead of opening an overlay. `LoginCard` fills the page below the navbar with its split illustration/form design, without a floating card frame or modal backdrop; its signup link navigates to `/signup`. |
| `/signup` | Client page | The navbar's **Join the Club** action navigates here. `SignupCard` fills the page below the navbar with its split illustration/form design, without a floating card frame or modal backdrop; its sign-in link returns to `/login`, and a validated `next` path is preserved when switching between these routes. |
| `/hackathons` | Server component | `HackathonCard`'s **Register Team** button links to `/hackathons/[slug]/dashboard` (middleware sends logged-out visitors to login first) and shows *Registration Opens Soon* / *Closed* from `is_registration_open`. The legacy `registration_form` link is no longer used for registration. |
| `/hackathons/[slug]` | Server component | Fetches the hackathon, active problem statements and public announcements anonymously. The CTA (`components/hackathons/HackathonCTA.tsx`) is a client island: it verifies the session with `fetchAndSyncCurrentUser()` **before** calling `my-team`, because a stale stored login would otherwise 401 and `fetchApi` would redirect a public visitor to `/login`. |
| `/hackathons/[slug]/dashboard` | Client page (needs the user's token) | One `GET /my-team/` payload drives the page: no team → invite cards + "Create a team" (`TeamFormModal`); team → members, leader-only controls (edit, `InviteMemberModal`, remove, make leader, cancel invite), leave, `RoundsTimeline`, `HackathonAnnouncementsFeed`, problem statement. Leader-only controls are hidden for members, but the backend is what enforces them. |
| `/profile` | Existing client page | `MyHackathonsPanel` lists the user's teams (`/my-teams/`) and pending invites (`/my-invites/`); it renders nothing when both are empty. |

`TeamFormModal` (create + edit) lets a leader choose between **Pick a statement** (`FormSelect` of active statements, showing domain and slots left) and **Open innovation** (title, domain with suggestions from existing statement domains, description — all required, validated client-side and again by the server, whose `field` errors are mapped back onto the inputs). The open-innovation option only appears when the hackathon has `allow_open_innovation`; when a hackathon has no statements yet the choice is *Decide later* / *Open innovation*. The dashboard and admin Teams drawer show an open-innovation team's problem with its `OI-<n>` ID.

`InviteMemberModal` debounces an exact-email lookup (`/user-lookup/`) and only enables "Send invite" when the server says `can_invite`. `RoundsTimeline` shows each round's status, the team's result and feedback only once the round is published, and a "Submit details" link to `/forms/{slug}` for the leader of a shortlisted team.

**Admin routes.** `/admin/hackathons` lists hackathons; `/admin/hackathons/[slug]?tab=` hosts six tab components in `src/components/admin/hackathon/` (Overview, Settings, Problem Statements, Teams, Rounds, Announcements). They share input/button class constants and datetime helpers from `shared.ts`. `ProblemStatementsAdminTab` creates statements without an ID field (the server generates and returns it) and uploads CSVs through `hackathonApi.admin.uploadProblemStatements` as `FormData` — `fetchApi` skips the JSON content-type for it and the BFF proxy forwards the multipart body untouched. Below the statements table it also lists the **open-innovation problems teams proposed themselves** (`OI-<team id>`, title, domain, team, status, and a viewer for the full description), built from the same `/teams/` payload the tab already loads, so organizers see every problem in play. The section shows whenever open innovation is enabled or any team has used it. The page uses `useSearchParams`, so it is wrapped in `<Suspense>`. `AdminNavbar` matches child entries with `pathname.startsWith(href + '/')` so nested routes still highlight "Modules → Hackathon Management", and each hackathon card in `EventsHackathonsTab` links to its manage page.

---

## 10. Shared UI Primitives

| Component | Purpose |
|---|---|
| `src/components/ui/FormSelect.tsx` | Themed listbox replacing native `<select>` (whose OS-drawn popup ignores the dark theme). Props: `value`, `options` (`{value, label, hint?, disabled?}`), `placeholder`, `onChange`, `allowClear`, `disabled`. Used by the responses viewer and the hackathon screens. |
| `src/components/ui/Modal.tsx` | Dialog shell with focus trap (`useFocusTrap`), Escape-to-close, backdrop click and body scroll lock. `busy` blocks closing while a request is in flight. |
| `src/components/ui/StatusPill.tsx` | Coloured status pill plus label/tone maps for team, round and round-entry statuses. |

---

## 11. Home Hero Scroll Intro: the Solar-System Journey

`src/components/hero-intro/` wraps `HeroSection` on `/` (`<HeroIntro><HeroSection /></HeroIntro>` in `src/app/page.tsx`). It is a WebGL scene (Three.js) pinned under the navbar for 1100% of the viewport height. The club is the Sun, with the real logo on its face. Twelve stops orbit it, each a realistic 3D object rather than a planet: four technology eras (the C hexagon, the HTML/CSS/JS shields, the Java cup, a binary tree for DSA), then eight club programs (awareness sessions, C workshops, the DSA crash course, coding events, HACKoverflow, CodeQuest, IconCoders, EdgeCase). Scrolling flies the camera from deep space to the Sun, past every planet in turn, out to the edge of the system, and back to the Sun, where the home page emerges from its light.

| Scene (scroll progress) | What happens |
|---|---|
| Void (0-0.08) | Near-black space and a distant Sun. "Every journey begins with curiosity." then "Every generation builds on what came before." A mouse cue ("Enter the orbit", a swipe hint on touch) invites scrolling. |
| Sun reveal (0.085-0.135) | The camera arrives at the Sun: "SRKR CODING CLUB" and "Coding · Creativity · Community". |
| Encounters (0.17 + 0.06 per planet) | For each planet the camera approaches, passes close and departs. A mission-control panel (index, chapter, title, one line, link) holds the side of the frame opposite the planet, and the planet's orbit line warms on approach and fades out at the encounter so it never cuts across the planet. |
| Outer space (0.885) | The camera pulls far out above the system. |
| Final reveal (0.912-0.962) | Back at the Sun, held high in the frame: "SRKR CODING CLUB", "Where curiosity becomes code. Where code becomes capability. Where builders find their orbit.", *Join the journey* (`/signup`) and *Explore events*. |
| Launch (0.968-1) | The camera dives into the Sun, light fills the frame, and the hero's emblem, headline and actions emerge as it clears. |

**Architecture**

| File | Responsibility |
|---|---|
| `solarSystem.ts` | The single source of truth: `PLANETS` (copy, link, orbit, starting angle, size, the stop's 3D object (`emblem`) and which side of the frame it holds), `JOURNEY` and `LAUNCH` (the scene timings), `encounterAt(i)` and `planetPosition(planet, progress)`. Stops orbit the Sun as the journey progresses (outer ones slower, as orbit^-1.5). The scene, the story layer and the HUD all read from it. |
| `HeroIntro.tsx` | Scroll pin (ScrollTrigger, no scrub), the DOM handoff timeline, cinema mode, skip/Escape/focus handling, the loader ("Initializing CCC system", then loading orbits, calibrating planets, system ready), HUD updates and orbit navigation. Lazily imports the WebGL scene. |
| `IntroStory.tsx` | The words of the journey in the DOM (readable, accessible), above the canvas: opening lines, the Sun title, one panel per planet and the final invitation. `choreographStory()` adds their tweens to the handoff timeline. |
| `IntroHud.tsx` | Mission control: "SRKR // Coding Club" with a status line, the "03 / 12" counter with the Technology to Community chapter, and (xl screens) an orbital nav down the right edge that jumps to any planet. HeroIntro writes the active planet via `data-active` and text content, never via React re-renders. |
| `introMath.ts` | `createTrack` (Catmull-Rom keyframes) and `smoothDamp` (critically damped follow). |
| `introEligibility.ts` | Who gets the intro, and the matching pre-paint script for cinema mode. |
| `webgl/createIntroScene.ts` | Renderer, camera rig and render loop. Owns all high-frequency state. |
| `webgl/journeyPath.ts` | The camera's flight, built from the planets themselves: one pose per scene, joined by splines. Each encounter is framed the way space photography frames a world: the camera stands on the day side, swung `PHASE` off the planet-Sun line and raised `ELEVATION` above the orbital plane, so the Sun is out of frame behind the viewer, the planet shows a lit face with a soft terminator, and the other planets fall away above the frame instead of crowding the planet or the panel. The swing is chosen so sunlight falls from the panel's side. On portrait screens the planet sits above the panel. Also `planetProximity`, `systemPresence` and `sunBrightness`. |
| `webgl/sun.ts` | Procedural photosphere (supergranule cells, fine granulation, small sunspots, faculae, limb darkening), corona, halo and faint turning rays, and the point light. The club logo is real 3D geometry: its outlines are traced from `public/logonobg.webp` into `webgl/clubLogo.ts` (generated; regenerate rather than hand-edit) and extruded with a bevel, a lacquered maroon bulb and brain with metal-orange rays. It stands just off the Sun's face toward the camera and steps aside when the camera dives into the Sun. |
| `webgl/emblems.ts` | Every stop's 3D object, built from geometry (no image assets). Technology eras: the C hexagon in its three blues with a white C, the HTML5 and CSS3 shields and the JavaScript square (numerals and lettering are `TextGeometry` in three's bundled Optimer Bold), the Java cup with two curls of steam, and a binary tree whose nodes light up in level order. Club programs: a glowing filament bulb (awareness), a laptop showing C code (workshops), a running chrome stopwatch (crash course), a gold trophy on a plinth (events), the `</>` mark (HACKoverflow), a brass compass whose needle settles (CodeQuest), a mentor and two builders (IconCoders) and a dark cube with glowing edges (EdgeCase). Bevelled, clear-coated and metal `MeshPhysicalMaterial`, lit by the Sun and soft studio reflections (`RoomEnvironment` set as the scene environment in `createIntroScene.ts`); dials and the screen are canvas textures. |
| `webgl/planet.ts` | `createPlanet` places a stop's object on its orbit and turns it toward the viewer with a slow sway and float. |
| `webgl/space.ts` | The starfield (with a galactic band like the Milky Way) and distant galaxies, orbit lines, and drifting dust. |
| `webgl/noise.ts` | Shared GLSL noise (`fbm`, `ridged`). |
| `webgl/quality.ts` | Device tier (high/medium/low: pixel ratio, star and dust counts, sphere detail) and the frame monitor that downgrades when FPS sags. |
| `webgl/textures.ts` | The generated glow texture and texture loading. |

- **Camera inertia.** Scroll sets a *target* progress; the loop eases the actual progress toward it with `smoothDamp`, samples the camera path from it, and damps the camera again, then banks slightly into turns. Fast scrolling accelerates, slowing settles, and reversing turns round smoothly. The pointer (or phone tilt) only adds a glance of about ±3°.
- **Story in lockstep.** Every DOM beat (opening lines, panels, final scene, wash, hero reveal) lives on one paused GSAP timeline played by the damped progress, so text and camera never drift apart.
- **Orbit navigation.** Nav buttons scroll to `trigger.start + encounterAt(i) * (end - start)`; the camera then flies there past the intervening stops.
- **Handoff.** `HeroSection` exposes `data-hero-emblem`, `data-hero-title` and `data-hero-reveal`. The intro animates the `--intro-rise`, `--intro-scale` and `--intro-filter` variables (see `globals.css`), which drive the independent `translate`/`scale`/`filter` properties and leave Framer Motion's `transform` alone.
- **Cinema mode.** While the intro plays, `<html data-intro-cinema>` hides every `[data-site-chrome]` element (the navbar and announcement banner). The root layout sets it before first paint via `INTRO_CINEMA_SCRIPT`; HeroIntro clears it as the page emerges, on skip, and on unmount. A CSS failsafe restores the chrome after 4 s if the intro never mounts.
- **Ways out.** *Skip intro* (fixed bottom-right, outside the pinned root), `Escape`, and tabbing into the hero all jump to the end.
- **Fallbacks.** `prefers-reduced-motion`, Save-Data, low-power touch devices and anyone who saw the intro in the last 7 days (`srkrcc_intro_seen_at` in localStorage) get the plain hero, with no pinned scroll. If WebGL fails to initialise, the intro removes itself and shows the plain hero.
- **Smooth scrolling.** Scroll only sets a target; the camera and every DOM beat follow the damped progress, so motion glides between wheel steps. The story layer animates only opacity and transform (no animated blur filters, no backdrop blur over the live canvas), which keeps each frame cheap.
- **Bundle.** `three` is only imported by the lazily loaded `webgl/` modules, so it never lands in the shared bundle.
- **Editing the journey.** To change a stop's words, link or object, edit its entry in `PLANETS`. Starting angles were tuned so no stop crosses the camera's path or crowds another stop's encounter; after changing an orbit, angle, size or the number of planets, re-check that (for example by sampling `createJourneyPath` against `planetPosition`) and check `JOURNEY.encounterStep`/`outerSpace` so the last encounter still ends before outer space.

---

## 12. Home Page Journey

The home page (`src/app/page.tsx`) tells one story: **from your first `printf` to your first hackathon**. Order: intro (Chapter 00) → hero → The Path (seven program chapters) → Up next → Built by students → Your turn. Section components live in `src/components/landing/`.

**Data.** `getLandingData()` in `src/lib/landing.ts` runs on the server and fetches `/events/`, `/hackathons/` and `/codequest/` in parallel; any failure yields `null`/empty, never an error page. It matches programs by name (`PROGRAM_PATTERNS`: awareness, C workshop, DSA, EdgeCase, HackOverflow, IconCoders), derives registration state, and formats dates in `Asia/Kolkata` on the server so server and client render identical text. Nothing about a program is shown unless the API provides it. Copy in `journeyContent.ts` only states confirmed facts (the programs, CodeQuest's daily problems, EdgeCase's two-week cadence, HackOverflow's 24-hour format).

| Piece | Notes |
|---|---|
| `JourneyTrace` | The signature line down the left that draws with scroll and ends on the final "Join the club" button. Sets `--trace-x` / `--trace-pad`; `PathNode` uses them to land on the line and lights up when its section arrives. |
| `Chapter` | Narrative + demonstration + outcome + one action. `tone` (`quiet`/`interactive`/`energetic`/`climax`) sets the rhythm. |
| `demos/*` | Terminal (Awareness), `hello.c` compile (C), bubble sort (DSA), streak route (CodeQuest), contest round (EdgeCase, labelled as an illustration), 24-hour dial (HackOverflow, over `DawnBackdrop`). |
| `useScrollSteps` | Maps a demo's scroll position to a step. Starts at the finished step, so server render, no-JS and reduced-motion all show the complete demo; React re-renders only when the step changes. |
| `UpNext` | Agenda list (date, title, status, one action) from the API, with an empty state pointing to `/events`. |
| `BuiltByStudents` | Renders only when `src/content/community.ts` has entries. Add real event photos there (WebP/AVIF in `public/community/`, specific `alt` text); no stock or AI-generated images. |
| `LiveLine`, `ActionLink`, `DemoFrame` | Shared status line, the two action styles (one gold pill per screen, underlined text links otherwise), and the demo surface. |

**Design tokens.** The journey uses the club's brand palette, the same one as the rest of the site. `journey-*` colors in `tailwind.config.ts` read RGB variables from `globals.css` and flip with the theme. Dark: background `#0D0E15`, surface `#151722`, text `#F5F5F5`, muted slate, accent brand orange `#FF7A00`, live states brand gold `#FFA500`. Light: the site's `#FAFAFC` and navy `#1A1A2E`, accent `#C2410C` (orange that keeps 4.5:1 contrast), live states burgundy `#8B2E3B`. The primary action uses the brand gradient (`#8B2E3B` to `#FF7A00` to `#FFA500`), matching `PillButton`. Type: Archivo (`font-display`, semi-expanded via `font-stretch: 112%`) for headings, Inter for body, JetBrains Mono only inside demonstrations.

**Fonts.** All four families load through `next/font/google` in `src/app/layout.tsx` (self-hosted, applied as CSS variables on `<body>`). The previous `@import` of Google Fonts in `globals.css` was being dropped by the bundler, so those fonts never loaded.

## 13. College Selection (Signup & Profile)

`src/components/CollegeSelect.tsx` is a searchable combobox used on the signup card and in the Edit Profile modal.

- **Data**: `GET /api/colleges/` through the BFF proxy (`fetchColleges` in `src/lib/colleges.ts`). It is a plain `fetch`, not `fetchApi`: the endpoint is public, so a 401 must never redirect to login, and the caller's `AbortSignal` must be honoured.
- **Debounce**: the search box is debounced 300 ms (`useDebouncedValue`).
- **Lazy loading**: `useCollegeSearch` loads 30 rows per page; an `IntersectionObserver` sentinel at the bottom of the list requests the next page. A new query aborts the in-flight request and restarts at page 1, so stale responses can never overwrite fresh results.
- **Default**: `value === null` means "not chosen": the UI shows SRKR Engineering College and signup sends no `college_id`, so the backend applies the default.
- **Other places**: shown on the profile page and the admin user drawer; selectable as a profile-bound question in the form builder, and matched by label ("College", "University") in form prefill.

Backend contract and import steps: `SRKRCC-Main_APPLICATION_BACKEND/docs/modules/colleges.md`.

**Not listed?** The dropdown's footer button switches `CollegeSelect` to a free-text input (`CollegeChoice.otherName`). The typed name is sent as `other_college_name` and stored on the user instead of a catalogue link; picking a catalogue college clears it. `displayCollegeName()` returns whichever one the member has.

**Stale sessions:** `redirectToLogin()` no longer bounces a member off `/login` or `/signup` when background calls 401 with an expired session cookie.

## 14. Hackathon Admin & Participant Conventions

- **Load errors:** admin tabs show `components/admin/hackathon/LoadError.tsx` (message + Retry) when their primary request fails. Never `.catch(() => [])` a primary list: an outage would look like "nothing here yet".
- **Profile fields:** `src/lib/profileFields.ts` is the single list of profile attributes a hackathon can require (and their labels). It mirrors `apps.forms.models.ProfileField`.
- **Draft hackathons:** new hackathons are `DRAFT` (admin-only). The Settings tab's "Publish hackathon" runs the server-side checklist; a failure returns `{code: 'PUBLISH_CHECKLIST', items: [...]}`.
- **Published results:** changing a published round decision needs `confirm_published: true`; the Rounds tab sends it automatically after showing a warning.
- **Choose Problem:** the public "Choose Problem" buttons link to `/hackathons/{slug}/dashboard?ps=<id>`; the dashboard opens team creation with that statement preselected and then clears the parameter.
- **Detail page errors:** a 404 from the API is a 404 page; any other failure renders an "unavailable" page instead of masquerading as one.
- **CSV exports** go through `downloadCSV`, which escapes spreadsheet formulas.

### Hackathon UX conventions (continued)

- **Confirmations:** use `useConfirmDialog()` from `components/ui/ConfirmDialog.tsx` (`await confirm({title, message, danger})`, render the returned `dialog` once) instead of `window.confirm`.
- **Dates:** hackathon dates are always shown in IST (`formatDateTime` appends "IST"), the same as the public detail page.
- **Public CTA state:** `useMyHackathonStatus(slug)` shares one cached "my team / invites" lookup between every CTA on a page; call `invalidateMyHackathonStatus(slug)` after a change.
- **Settings:** the hackathon Settings tab tracks unsaved edits (sticky save bar, `beforeunload` guard).
- **Background polling** (notification bell) passes `silentAuth` to `fetchApi` so an expired session does not redirect the visitor away from a public page.
- **Combobox pattern:** the invite search follows the same ARIA combobox/listbox pattern as `CollegeSelect` (arrow keys, Enter, Escape closes the list only).

### Hackathon extras

- **Email invites:** when a leader types an email with no account, `InviteMemberModal` offers "Email them an invite" (`hackathonApi.inviteByEmail`). Pending ones show on the dashboard (`pending_email_invites`) and count against the team's slots.
- **Forming teams:** the admin Overview tab lists teams below the minimum size with a confirmed "Remind leaders" action.
- **Locked problem:** the participant `TeamFormModal` hides the problem section when the team already has a round entry (`problemLocked`).
- **FAQ:** edited in Settings (organizer FAQ); `HackathonFAQSection` shows it instead of the standard FAQ when present.

### Public hackathon page layout

`/hackathons/[slug]` is one scrolling page (not tabs): banner, header card (format, title, organizer, logo, team size, deadline, venue, tag line), a sticky `SectionNav` and the sections **Stages & Timeline**, **Details**, **Dates & Deadlines**, **Prizes**, **Problem Statements**, **Announcements** and **FAQs**. Sections with no content are hidden and drop out of the nav. Section ids double as URL hashes (`#problems`, `#faq`, ...). On large screens a sticky registration card sits beside the content; on phones the CTA is inline in the header card. Components live in `src/components/hackathons/page/`; date rows come from `buildDateRows` in `src/lib/hackathonPage.ts`. Every field it shows is editable in Admin > Hackathon > Settings, and the timeline is curated in the admin **Public Timeline** tab.

### Public timeline

`StagesTimeline` (public) and `TimelineAdminTab` (admin) share `StageEntry`/`StageMarker` and the visuals in `components/hackathons/page/stageVisuals.ts` (tones, icons, `stageStatus`, `relativeTo`). Each entry shows a date badge or icon in the stage colour, an IST schedule line with a live hint ("Starts in 2 days", "Ends in 6 hours"), a **Live now / Up next / Completed** pill, an optional label chip, location, a clamped Markdown description with Read more, and an optional button. Status is computed after mount (`now` starts as `null`) so server and client markup agree. The admin tab has a live preview, reordering, per-stage visibility, and **Import from rounds**.

### Problem statement admin

The Problem Statements tab has a **Domains** panel (`ProblemDomainsPanel`: chips with usage counts, remove disabled while a statement uses the domain) above the list. The add/edit form picks the domain from that list (with "+ New domain" inline), edits tags with `components/ui/TagInput.tsx` (chips, Enter/comma to add, suggestions from tags used elsewhere), and has an "Open for teams to pick" switch. No ID or display-order field: IDs are generated and order is changed with the arrows. The public explorer's domain pills follow the configured domain order.

## Hackathon visibility and deletion (admin)

- `useHackathonLifecycle` (`src/components/admin/hackathon/useHackathonLifecycle.tsx`) owns hide, show and delete for a hackathon. The admin list (`/admin/hackathons`) and the Settings tab both use it, so the confirm dialogs and toasts stay identical. Render its `dialogs` once.
- Hide and show are for admins and club leads. Delete is admin only and goes through `DeleteHackathonDialog`: it loads `GET /hackathons/{slug}/delete-impact/`, offers "Hide instead", and enables the button only once the slug is typed (the API also requires `?confirm_slug=`).
- `is_hidden` means hidden by an admin or by the `visible_from` / `visible_until` window; `is_manually_hidden` means hidden by an admin. Show only clears the manual hide, so a window-hidden hackathon is changed from its dates in Settings.
- `Modal` (`src/components/ui/Modal.tsx`) renders through a portal to `document.body`. An inline `fixed` overlay inside a `glass-panel` (backdrop-filter) is positioned against that panel instead of the viewport.
- Dialogs: `Modal` takes an optional `footer` (pinned Save/Cancel; wire the submit button to the form with `form="id"`), keeps its header pinned, opens as a bottom sheet on phones and stacks safely with confirm dialogs. Any other full-screen overlay should render through `src/components/ui/Portal.tsx`.
- The hackathon Settings tab has a **Linked form** field (`registration_form`), so admins can link, change or unlink a Form Builder form after creation; it was previously only settable in the create panel. Round "details forms" are set per round in the Rounds tab.
- Hackathon banners: Settings > Banner framing (`BannerCropEditor`) saves a focal point and zoom as `banner_crop`. `BannerImage` (`src/components/ui/BannerImage.tsx`) applies it with `object-position` + `transform: scale`, in the public 16:6 frame and in the editor preview, so both look identical.

## Hackathon event operations (admin and participant screens)

- **Admin tabs** (`/admin/hackathons/[slug]`): *Registration controls* (modules, capacity and waitlist, eligibility, rules, extra questions, problem reveal time), *Submissions*, *Judging* (rubric, judges, leaderboard), *Check-in* (scanner and volunteers), *Results & certificates* (awards, publish, certificate wording) and *Public page* (mentors, judges, sponsors, contacts, links, venue map). Module tabs appear only while the module is switched on (`hackathon.features`). Settings forms share `useHackathonPatch`, `ObjectListEditor` (repeatable records) and `Switch`.
- **Create panel** asks for the modules and a team cap up front; everything is editable later.
- **Participant screens:** the dashboard adds a registration-details card, project submission (`SubmissionPanel`), the personal check-in QR, the certificate card, results notice and team-finder toggle. Rules and extra questions are collected by `RegistrationDetailsFields` in the create-team modal and `AcceptInviteModal`. New routes: `/hackathons/[slug]/finder`, `/judging`, `/check-in` (volunteers), `/certificate` (print to PDF), and the public `/certificates/verify/[code]`.
- **Public page** gains Results, Project showcase, Rules, Mentors, Judges, Sponsors and Contact sections (only when there is something to show), an "Add to calendar" (.ics via `src/lib/calendar.ts`) button, a places-left fact and a waitlist-aware register button.

## Roles, permissions and the idea phase (hackathons)

- **One control room, two doors.** `HackathonManager` (`src/components/admin/hackathon/HackathonManager.tsx`) renders every management tab. Admins open it at `/admin/hackathons/[slug]`; people with a role in just that hackathon open `/hackathons/[slug]/manage`. Tabs shown = the caller's permissions (`GET /hackathons/{slug}/my-permissions/`) intersected with the modules switched on; the server enforces the same rules, so hiding a tab is only convenience.
- **Team & roles tab** (`RolesAdminTab`): add someone by account email, pick Organizer, Judge or Volunteer, then tick exactly which permissions they get. Delegates can grant only what they hold. `StaffShortcuts` shows "Manage", "Score projects" and "Check people in" links on the hackathon page and dashboard to anyone who has them.
- **Idea (phase 1) and project (phase 2):** the admin switches on `ideas`, sets its window and whether ideas need review and whether the project phase needs an accepted idea (Ideas tab). Participants get `IdeaPanel` before `SubmissionPanel`; the project panel explains why it is locked while the idea is pending, needs changes or was rejected. `SubmissionPhases` shows both phases side by side to organizers.

## Rounds and idea scoring (hackathons)

- `RoundsAdminTab` now shows each round's kind, a shortlist target with progress ("12 of 10 planned"), the dates-derived status, up/down ordering and an "Evidence" column (idea status and score, project score, check-ins) next to each team. An empty hackathon can add suggested rounds (idea review, project review, final pitch) in one click.
- **Check-in day-of tooling:** `CheckInConsole` gives each scan a tone (green fresh, amber repeat with time and volunteer, red refused, blue queued) with a beep/vibration (`lib/scanFeedback.ts`), a recent-scans list with undo, and an offline queue (`lib/checkInQueue.ts`, localStorage per hackathon). A scan that fails with no HTTP status is saved with its `scanned_at` time and replayed on the `online` event or every 30s; the server judges the check-in window at that time, so late replays are fair. The admin Check-in tab sets `check_in_opens_at` / `check_in_closes_at`; `CheckInCard` shows the opening time instead of a QR code outside the window. The round rule `ALL_CHECKED_IN` needs every team member to have arrived. The roster is searched, filtered and paged by the server (`Show more` grows the page; export walks all pages), organizers see people whose team is not registered under `CheckInHeldBack` and can let them in with an audited reason, the QR on `CheckInCard` rotates (the card's 20s poll refetches it), `Big screen` shows a projector-friendly counter, and `CheckInNoShows` (admin tab) reminds absent people and withdraws no-show teams so the waitlist moves. `CheckInStats` (admin tab) charts arrivals and scans per volunteer. The console also has a torch toggle (shown only when the camera reports torch support), a paste/type code box for devices without a camera or with a USB keyboard-style scanner, and hides the roster fetch error while the phone is offline. A queued scan is retried on network failures and on 408/425/429/502/503/504; any other server answer drops it and shows the refusal. `e2e-audit/check-in-flow.mjs` drives all of this in a real browser against the stand-in API (35 checks).
- **Create / edit team modal:** `TeamFormModal` picks the problem with `ProblemPicker`. At 1024px and wider it shows a searchable, domain-filtered list beside the full description (the modal grows to max-w-4xl, 5xl at 2xl); below that the field opens a full-height bottom sheet with the same list and shows the description, collapsed, under the field. Search and chips use `lib/problemPicker.ts` (every typed word must match code, title, domain or tag). While the sheet is open the outer dialog is `busy`, so Escape closes only the sheet. When the organizers ask for rules or questions, create mode is two steps (Team, then Details) with `Next` / `Back`; the footer is pinned through the Modal `footer` slot so it never scrolls away on a phone. A server error for a step-1 field returns to step 1. `FormSelect` now portals its list to `<body>` (positioned against the button, opening upward near the bottom), wraps long labels and adds a search box past 12 options (`searchable` overrides). `e2e-audit/team-modal.mjs` checks the modal at 360, 390, 768, 1024, 1280, 1920 and 2560px.
- **Exports:** every tabular download is rendered by the server (one contract: `<scope>-<kind>-YYYYMMDD_HHMMSS` file name, UTF-8 BOM, formula protection, readable headers, Yes/No, IST dates, CSV / Excel / JSON). The browser only saves the file: `components/ui/ExportMenu.tsx` is the single Export control (format menu, busy state, error toast) and `lib/exportApi.ts` has `downloadServerExport` (GET) and `downloadDatasetRows` (a DMC dataset for chosen rows, waiting for a background job when it is large). Hackathon screens call `hackathonApi.exportFile(slug, kind, format, params)` (teams pass the ids on screen, rounds pass the round), attendance uses `forms/<id>/attendance/report/export/` and Members uses the DMC users dataset. The old browser CSV builders (`downloadCSV`, the hand-written Members CSV) are gone. `e2e-audit/export-flow.mjs` drives every Export control (47 checks).
- **Withdrawing a team:** the only member opens `WithdrawTeamModal` (a reason is required; it explains whether the organizers must approve, and the per-person team limit) instead of a plain confirm. A request that waits shows `WithdrawalNotice` on the dashboard (leader can cancel; a denial shows the organizers' note) and the Withdraw button is disabled meanwhile. Organizers see `WithdrawalsPanel` at the top of the Teams tab: requests with Approve / Keep team (optional note), people who created or withdrew several teams with "Allow one more team", and recent decisions. Creating a team past the limit, or too soon after withdrawing, shows the server's message in the create dialog.
- `RoundAutoShortlist` ("Pick teams by rule") previews who a rule selects, then applies it; if the result exceeds the round's target it asks first. Which rules appear depends on the modules switched on (`roundKinds.ts`), and the default rule follows the round's kind.
- Judging has a second rubric for **ideas**. Admins switch between Projects and Ideas in the Judging tab; judges get the same toggle on `/hackathons/[slug]/judging` once an idea rubric exists. Idea scores show on the Ideas tab and can drive round shortlisting.

## Contrast, landmarks and form conventions (UI/UX audit, October 2026)

Full audit: `docs/ui-ux-audit/`. The rules that came out of it, so new screens do not reintroduce the problems:

- **Colour on accent fills.** Text on a solid accent fill uses `text-journey-on-accent` (token `--journey-on-accent`: the dark ground in dark theme, the off-white in light theme), never `text-white`. White on `#FF7A00` is 2.6:1. Hover on such a fill is `hover:opacity-90`.
- **Accent as text.** Use `text-journey-accent` (the theme-aware token: `#C2410C` light, `#FF7A00` dark), never `text-[#FF7A00]` (2.55:1 on light). On an accent tint (`bg-journey-accent/10`) use `text-orange-800 dark:text-journey-accent`.
- **Grey text.** `text-slate-500` needs `dark:text-slate-400` (4.04:1 on the dark ground otherwise); on light surfaces use `text-slate-500` or darker, not `text-slate-400` (2.5:1). Status text: `text-rose-600 dark:text-rose-400`, `text-amber-700 dark:text-amber-400`, `text-emerald-800 dark:text-emerald-300` on tints. Surfaces that stay light in both themes (the certificate sheet, email previews) must not get `dark:text-*` classes.
- **Focus.** The global `:focus-visible` ring and the shared input focus colour use `journey-accent`, which clears the 3:1 non-text bar in both themes.
- **Landmarks.** The root layout owns the only `<main id="main-content">` and a skip link. Pages and components render `<div>`, not `<main>`.
- **Page titles.** Client pages cannot export `metadata`; give the route a small server `layout.tsx` that exports `metadata: { title }` (the site template appends the club name). Done for the hackathon participant routes, `/login`, `/signup` and `/admin/hackathons`.
- **Form errors.** Use `FieldError` and `fieldErrorId` from `components/ui/InputField.tsx`: `role="alert"`, linked to the control with `aria-describedby`. Controls that are not native inputs get `aria-label` / `aria-labelledby` (`FormSelect`, `TagInput`, `MarkdownEditor` accept them). Bind every `<label>` to its control (`htmlFor` + `useId`).
- **Inputs on phones are 16px** (`text-base sm:text-sm`), including the admin `INPUT` constant, so iOS does not zoom on focus.
- **`FormSelect`** is keyboard operable (arrows, Home/End, Escape, Tab). Escape closes only the list, so a dialog around it stays open.
- **Tab strips** (`HackathonManager`, `SectionNav`) keep the active tab scrolled into view; `HackathonManager` follows the ARIA tab pattern (roving tabindex, arrow keys, `tabpanel`).
- **Admin navigation** switches to the hamburger below `xl` (1280px); the desktop bar needs about 1211px.
- **Touch targets:** at least 24px (WCAG 2.2 AA), 44px for primary controls on phones.
- **Audit tooling** lives in `e2e-audit/` (stand-in API, 8-viewport crawler with axe, contrast and tab probes, before/after flow checks). See its header comments for usage; none of it runs in the normal test suites.

## Idea and project submissions: PDF decks, previews, link rules (October 2026)

- **Decks** accept `.ppt`, `.pptx` and `.pdf` (`DECK` in `src/lib/ideaUpload.ts`, `idea_files.py` on the backend). The server still checks the file's first bytes, so a renamed file is refused.
- **Preview.** `FilePreviewDialog` shows a PDF in the browser's own viewer (iframe) or an image. A file just picked is previewed from a blob URL (nothing leaves the browser); a saved file is fetched through a 60-second signed link requested when the button is pressed (`IdeaFileActions`, used by the team page and the admin Ideas tab). A saved idea deck in PowerPoint (`.ppt`/`.pptx`) opens in Microsoft's Office web viewer (`source.kind === 'office'`): `hackathonApi.ideaDeckOfficeLink` returns a 10-minute signed backend URL ending in the file's extension, which the viewer (`view.officeapps.live.com/op/embed.aspx?src=…`) fetches and the backend redirects to storage. The file therefore passes through Microsoft, and the viewer cannot reach a `localhost` backend, so it only works on a deployed backend. Other PowerPoint files (the idea template, a deck just picked) stay download-only. Judges get the same preview: the idea-judging page uses `IdeaFileActions`, and round judging (`JudgeTeamScoring`) has a "View the slides" button driven by `material.idea.deck_file_type`, the slides' extension only, since the file name could name the team in a blind round. The CSP (report-only) allows `frame-src 'self' blob: https://view.officeapps.live.com` plus the upload origins.
- **Link rules** live in `apps/hackathons/link_rules.py` (authority) and are mirrored for instant feedback in `src/lib/validation/submissionLinks.ts`: https only, no credentials, no localhost/private/`.local` hosts, at most 200 characters; repo links need a code host and `owner/repo`; video and LinkedIn links are host-allowlisted. Demo and slides links may be any public site. Reachability is not checked on purpose: the server fetching a team-supplied address would be a request-forgery door.
- **Detail rules:** project title ≥ 3 characters, description ≥ 30; idea title ≥ 3, problem and approach ≥ 20. The forms check links before sending (no round trip) and keep what was typed when the server refuses a save.
- **Admin sees projects** in Projects (phase 2): the table plus a "Read project" dialog with the whole description, tech and links.
- **Live tests** (`e2e-live/`, real Django + moto S3): `hackathon-submissions`, `hackathon-idea-pdf`, `hackathon-ideas`. Delete `.next` first if a production build exists. Moto ignores the download filename override that real S3 honours.

### Check-in sessions and team codes (frontend)

- **Sessions.** An event can check people in several times (arrival, lunch, Day 2 morning). `CheckInSessionsManager` (admin Check-in tab) sets the days (1-14) and slots per day (1-3), "Match the event dates" fills the days from the event, and each generated session has its own card: name, opens/closes, what volunteers may scan (`BOTH`, `MEMBERS`, `TEAMS`) and the switches *needs arrival first*, *counts toward the certificate*, *switched on*. The arrival (main) session has no switches: certificates, round rules, no-shows and the arrival count all use it.
- **Volunteer console.** `useCheckInSession(slug)` loads the sessions, remembers the chosen one in `hackathon-check-in-session:<slug>` and falls back to the arrival session (`pickSession`). `CheckInSessionBar` shows the session in large type and hides itself when there is only one, so single-session events look as before. Every scan, list tick, undo and roster call carries the session.
- **One scanner, two kinds of code.** `hackathonApi.checkIn.scan` returns `kind: 'member'` (checked in) or `kind: 'team'`. A team code opens `TeamScanSheet` beside the camera: nobody is pre-ticked, "Select everyone present" ticks the rest, people who have not arrived are blocked unless an organizer lets them in with a reason, each person gets a result line and the whole batch can be undone in one tap. Team scans need a connection; person scans still queue offline.
- **Offline queue** (`src/lib/checkInQueue.ts`) stores the session with each scan (`enqueueScan(slug, code, session?, scannedAt?)`); a scan without one means the arrival session. A team code that reaches the queue is reported as "scan it again now" instead of being retried.
- **Participant card** (`CheckInCard`): tabs "My code" / "Team code" (the team code opens the team's list, it checks nobody in) and a list of the sessions with the person's standing in each. With several sessions the code stays visible after arrival.
- **Export and no-shows.** The console's Export downloads the list of the session being scanned (`exportFile(slug, 'check-in', format, { session })`, only sent when there are several sessions). `CheckInNoShows` has a session picker: reminders go to people missing from that session; withdrawing teams is offered for the arrival session only. The participants export gets an "Attended: <session>" column per later session automatically.
- **Stats** (`CheckInStats`) can be switched per session and say how people were checked in (own code, team code, ticked from the list).
- **Tests:** `checkInQueue`, `useCheckInSession`, `CheckInSessionBar`, `TeamScanSheet`, `CheckInConsole`, `CheckInCard` and `CheckInPanels` (sessions manager, `daysBetween`, stats). Browser: `node e2e-audit/check-in-flow.mjs <base>` (56 checks against the stand-in API, which now serves two sessions, team codes and batches).

### Paying the fee when a team registers (frontend)

- **Setting.** `Hackathon.payment_stage` (`NONE`, `REGISTRATION`, `IDEA`) says when the fee is paid. The admin **Payments** tab (`PaymentsAdminTab`, needs the `teams` permission) holds the fee form (`PaymentSettingsPanel`: stage, amount, how to pay, QR upload; needs `settings`) and, for `REGISTRATION`, the queue. The Ideas tab no longer edits the fee; it only says where it is set.
- **Leader.** With stage `REGISTRATION` and a fee, `TeamFormModal` gets a last **Payment** step (`TeamPaymentStep`: amount, QR, note, screenshot, transaction ID). The screenshot is uploaded before the team exists (`uploadRegistrationPayment`, `/payment-files/`), and `createTeam` sends `transaction_id` and `payment_file_id` with the team. The submit button reads "Pay and create team" and stays disabled while the screenshot is uploading. Field errors from the server (a reused transaction ID, a screenshot that is gone) go back to the payment step and keep what was typed.
- **Dashboard.** A team in `PAYMENT_PENDING` or `PAYMENT_REJECTED` shows only `TeamPaymentCard` (no members, invites, idea, submission, rounds, check-in or finder). Pending: waiting message, amount, reference, "Cancel and start again" (confirm, then `cancelPendingTeam`). Rejected: "Your payment could not be verified. Please contact the club representatives." with the hackathon's `contacts`; no refund wording and never the organizers' reason.
- **Organizers.** Each payment shows team, leader contacts, amount, reference, time and the screenshot (preview or download through a 60-second link, `IdeaFileActions` with `link`). Verify (confirm), Reject (optional reason, organizers only), Reopen, Remove team (confirm). A payment another organizer already handled comes back as `PAYMENT_ALREADY_HANDLED` and the list reloads. The Teams tab filters by the two payment statuses and sends organizers to Payments instead of the status control; the Overview shows a banner while payments wait.
- **Export.** The Payments tab has an Export menu (`exportFile(slug, 'payments', format)`): every payment including cancelled and removed teams, with a column for money to settle.
- **Live end to end, part two** (`e2e-live/registration-payment-people.live.spec.ts`, 13 scenarios): a Pixel 7 phone for the leader and the organizer (every step fits, no sideways scroll, tappable buttons and contacts), a member leaving a paid team (it drops to forming but keeps its seat and its payment), the leader withdrawing (payment record stays, money flagged to settle, cooldown before a new team), and a registered team asking to withdraw until an organizer approves.
- **Live end to end** (`e2e-live/registration-payment.live.spec.ts`, 22 scenarios against the real backend and a moto S3 server, no mocks): setup, validation, duplicate references, pending, verify / reject / reopen / cancel / remove, export, two organizers racing, seats with and without a waitlist, an already full hackathon, reminders, and hackathons with no fee. Start moto first (`moto_server -p 4566`, any Python with `moto[server]`), then `LIVE_SLOWMO=350 LIVE_VIDEO=1 pnpm test:e2e:live --headed e2e-live/registration-payment.live.spec.ts`; screenshots land in `test-results/live/payments/`.
- **Tests:** `TeamFormModalPayment`, `TeamPaymentCard`, `PaymentsAdminTab` (queue and settings), `IdeaFileActions`. Browser: `node e2e-audit/payment-flow.mjs <base>` (66 checks on phone and desktop against the stand-in API: pay, duplicate reference, pending, reject, reopen, verify, cancel, no fee).

### Admin Users and Members pages (user directory)

- **One component, two pages.** `components/admin/directory/UserDirectory.tsx` is behind `/admin/users` (everyone) and `/admin/members` (only people holding a Club ID, `scope="members"`). The old `UsersTab` and `MembersTab`, which loaded 500 people into the browser and searched only by name, are gone.
- **Server-side everything.** `lib/hooks/useUserDirectory.ts` keeps the filters in the page address (so a filtered view survives a refresh and can be shared), asks `GET /auth/users/directory/` for one page of 25, loads the numbers from `.../summary/` and shows only the newest answer. Typing is debounced 300 ms into the address. `lib/userDirectory.ts` holds the types, `toQuery` / `fromSearchParams` and the API calls.
- **Verification is visible.** Every person has a badge (Verified, Unverified with days left, Overdue, Disputed). The summary tiles double as filters. The detail drawer shows the verification state and, for a full Admin only, **Mark as verified** (after a confirmation), **Resend link** and **Extend** (3-30 days); a Club Lead sees the state and a note that only an Admin can act.
- **Controls kept.** Inline role and membership-status selects (becoming an affiliate still asks for a Club ID first, a Club Lead cannot grant Admin or Club Lead), copy Club ID, edit, export (every person the filters match, up to 5000) and, on Members, an email to everyone the filters match (the count is confirmed before sending).
- **Checks.** `UserDirectory` and `userDirectory` unit tests, and `e2e-audit/directory-flow.mjs` (42 browser checks, desktop and phone). Backend: `docs/admin/user-role-management.md`.

### Member management against the real backend

`e2e-live/member-management.live.spec.ts` (16 scenarios, real Django and a throwaway database, nothing mocked) covers: the Users directory (verification badges, the tiles as filters kept in the address across a refresh, search across the whole directory, mark verified after a confirmation, extend the deadline, resend the link and read it from the mailbox), a Club Lead's read-only view, the Members page listing only Club ID holders, the Club ID panel (look-up, assign, a refusal shown inside the dialog, reserve then register and receive the id, move with the id typed again, clear and retire, history with reasons, counters), comparing a real two-sheet `.xlsx` (sheet choice, column suggestions, link, use the sheet's id, invite with the email and the reservation, export download, the invited person receiving the id on registering), club membership requests from the profile to the approval (blocked profile, ask, banner and queue, approve with notification, email and celebration, decline with a reason and the wait), and phone widths. Run it with `pnpm test:e2e:live e2e-live/member-management.live.spec.ts` (add `--headed` and `LIVE_SLOWMO=600` to watch). Helper commands it uses are in `e2e-live/django/helper.py` (`set_verification`, `user_state`, `club_id_state`, `make_sheet`).

### Club membership requests (profile card and the Requests tab)

- **The person** sees a "Club membership" card on their profile (`components/profile/ClubMembershipCard.tsx`): a member sees their Club ID; someone who can ask gets an optional message and one button; someone who cannot is told exactly why (email not verified, which profile fields are missing, suspended, waiting for a decision, or the wait after a decline) with a "Fix this" link; a waiting request can be withdrawn; a declined one shows the organizer's reason. If an id was reserved for their email, asking attaches it at once and they are a member with no queue.
- **Organizers** get a **Requests** tab first in the Club IDs panel (`components/admin/clubids/RequestsTab.tsx`) with the waiting count on the tab and a banner on the panel. Each request shows the person (verified email, roll number, branch and year, college, phone, when they signed up and asked) and what they wrote. An Admin approves (asks first; the person gets the next Club ID, becomes an affiliate and is told by notification and email) or declines (a reason is required and shown to the person), and can select several and approve them together; a Club Lead only looks. Filters are Waiting, Approved, Not approved, Withdrawn and All, with counts, and a search by name, email or roll number.
- **Checks.** `Membership` unit tests and `e2e-audit/membership-flow.mjs` (42 browser checks, desktop and phone). Backend: `docs/admin/club-membership-requests.md`.

### Admin Past Members page (`/admin/reconcile`)

- **What it does.** Compares an old member sheet (name, email, Club/Affiliate ID) with the accounts without changing anything. `components/admin/reconcile/`: `ReconcileWorkspace` (list of earlier comparisons, kept in the address as `?run=`), `UploadWizard` (choose the file, the sheet, which column is the name, email and ID, with suggestions and the first rows shown), `RunView` (the results) and `RowCard`.
- **The results** are grouped: **Matches**, **Link a Club ID** (the account exists and has none), **Mismatches** (different id in the app, the id belongs to someone else, the id is under another email, reserved for someone else, retired), **No account**, **Check the sheet** (unreadable, repeated, no id) and **Not in the sheet** (app members who are missing from it). Every row says in a sentence why it landed there, shows the account found by email and the holder of the id, and offers only the choices that apply.
- **Choices (Admin only; a Club Lead can look and export).** Link the sheet's id to the account; use the sheet's id instead of the app's (needs a reason); keep the app's value, follow up later or dismiss (nothing changes); invite a person with no account (their id is reserved for that email and they get one email with a sign-up link); link a retired id (confirmed). **Link all** and **Invite all** work on the open rows and ask first with the count; the count the person saw is sent so a changed list is refused, and a row that fails is reported with its row number while the rest go ahead. **Check again** re-reads every row against the accounts as they are now; the list itself also shows current state.
- **Export** the report (all rows or the current group) or the members not in the sheet, as CSV, Excel or JSON. Checks: `Reconcile` unit tests and `e2e-audit/reconcile-flow.mjs` (66 browser checks, desktop and phone, Admin and Club Lead). Backend: `docs/admin/past-member-reconciliation.md`.

### Admin Club ID panel (`/admin/club-ids`)

- **What it is.** `components/admin/clubids/ClubIdPanel.tsx`: totals (holders, reserved, retired, next number of the year), a look-up box (a Club ID, a name or an email), and tabs **Registry** (everybody holding an id, ordered by id, filter by series and status), **Reservations** (held ids with Release), **Counters** (next id, in use, highest, gaps, Move counter) and **History** (every change, who did it and why, filterable). The tab is kept in the address (`?tab=`). A link to it sits in the Modules menu and on the Members page.
- **Who may do what.** An Admin changes: give the next number, assign a particular id, reserve one for an email, move one between people, clear one, move a counter, release a reservation. A Club Lead sees everything and gets no change buttons (the server enforces it too). Every change asks for a reason (kept in the history); moving and clearing also ask for the id to be typed again; the server's refusal (id held, reserved for someone else, retired, counter not forward) is shown inside the dialog, which stays open.
- **Checks.** `ClubIdPanel` unit tests and `e2e-audit/club-id-flow.mjs` (48 browser checks, desktop and phone, Admin and Club Lead). Backend rules: `docs/admin/club-id-registry.md`.

### Hackathon admin: Overview and Team Finder

- **Overview** (`HackathonOverviewTab`, parts in `OverviewParts.tsx`): a "Needs attention" strip (payments to check, ideas to review, teams below the minimum, waitlist; "All clear" when empty), five KPI tiles (teams, participants, places left, checked in, fees verified or rounds), the busiest problem statements first with the rest behind search, rounds as stacked bars, and the participant breakdown as branch/year/college tabs. It uses the theme tokens (`journey-*`). Seats, check-ins, waitlist, ideas and fees come from the analytics, ideas and payments endpoints and are optional: a missing permission just hides that number. `AnalyticsPanel` takes the parent's data (`data` prop) so nothing is requested twice.
  **Live Overview (group 1).** The tab now takes the `hackathon` and builds on `lib/hackathonOverview.ts` (pure helpers: milestones, countdown, IST text, `isEventDay`, running totals and pace projection, `moneySummary`) and `lib/hooks/useLiveSection.ts`. Each block (stats, analytics, ideas, fees, finder, withdrawals, check-in sessions and no-shows) is its own `useLiveSection`: it loads and fails alone, keeps the previous numbers when a refresh fails, polls every 30–60 s only while the tab is visible, uses only the newest answer and makes no request when its module is off. A 403 means "not for you" and is silent; any other failure of an optional block shows in `SectionNotice` ("Could not load: …", Try again). The page shows "Updated X ago" and a Refresh button, and a 30-second clock keeps countdowns true. Cards in `components/admin/hackathon/overview/`: `DeadlineStrip` (next date with countdown, amber under 2 days, red under 6 hours, IST, plus the next two dates), `TrendCard` (running total as SVG with the participant limit, a projection sentence from the last week's pace once there are 3 days of data, and a numbers table), `MoneyCard` (verified / waiting / rejected, money still to settle, payments waiting over 24 h), `EventDayCard` (shown only around the event when check-in is on: arrivals per session, people not yet arrived, confirmed "Remind them" while the arrival window is open). The attention strip also counts withdrawals waiting for an answer, payments waiting over a day (red) and teams without an idea close to or after the idea deadline. All dates are shown in Indian Standard Time. Tests: `hackathonOverview.test.ts`, `useLiveSection.test.tsx`, `OverviewCards.test.tsx`, `HackathonOverviewTab.test.tsx`.
  **Overview, groups 2 and 3.** One request now feeds the page: `GET /api/hackathons/<slug>/overview/` (backend `overview.py`, permission `insights`) returns `stats`, `analytics` and the optional parts `ideas` (counts, teams without an idea), `payments` (stage, fee, light rows), `finder` and `withdrawals` (pending count). A part is `null` when its module is off or the person lacks its permission (named in `hidden`), or when it failed (named in `errors`, shown by `SectionNotice`): one broken part never blanks the page. `HackathonStatsView` and the overview share `stats_payload`. Only check-in sessions and no-shows are still loaded separately, and only on event day. New on the page: a **stage strip** (`StageStrip`; `currentStage` picks Registration, Ideas, Selection, Event day or Results from the dates, ideas only when that module is on) that also reorders the blocks (`BLOCK_ORDER`: sign-ups first while registering, the pipeline while selecting, arrivals on the day); a **pipeline** (`PipelineCard`, `pipeline()`): registered teams down to winners with the share left and the teams lost at each step (steps after the last one anybody reached show no loss, steps of modules that are off are left out; the backend funnel gained `ideas_approved` and `scored`); **problem statements by domain** (a tab on the uptake card: statements nobody picked and full ones per domain; the stats payload now carries `domain`); **Share status** (`ShareSummary`: a plain-text WhatsApp-style message built from the numbers when the dialog opens, editable, copied with one click); and a **comparison with the last edition**: `Hackathon.cloned_from` (migration `0036`, set by `CloneService`) lets `analytics.previous_edition` report the earlier edition's people and teams at the same point of its registration (time since registration opened, capped at its close) and at the end, shown in the sign-ups card as "N ahead / N behind". Hackathons cloned before this change have no link, so they show no comparison. Checks: the live spec `e2e-live/overview.live.spec.ts` (18 scenarios against the real backend: stage, next date, numbers vs the database, money, single request, trend and last edition, block order, pipeline, domains, share status and clipboard, a failing part, a failing page, permissions at the API, event day with reminder, empty and full hackathons, every stage, phone, dark theme, keyboard; helper commands `make_overview_hackathon`, `add_payment`, `add_ideas`, `add_withdrawal`, `arrive`, `set_stage`, `staff_perms` in `e2e-live/django/helper.py`), `e2e-audit/overview-flow.mjs` (24 browser checks, desktop dark and phone light), backend `test_overview.py` and the clone/analytics tests in `test_event_ops.py`.
- **Payment steps** (backend `payment_steps.py`): a per-person fee (cheaper for club affiliates) owed by the teams shortlisted in a round. Organizers set steps up and check payments in `PaymentStepsPanel.tsx` (Payments tab: step list with counts, add/edit form, QR upload, queue with screenshot preview, verify / reject with a reason, remind, export). Teams see `StepPayments.tsx` on the dashboard: the member-by-member breakdown, the total, how to pay and the status; only the leader submits (screenshot via `uploadStepPayment`, transaction id), and after a rejection pays again. `PaymentQr` takes `loadLink` for a step's QR code.
  **Member details** (backend `payment_step_details.py`): a step can ask for each member's T-shirt size, ask members from outside the host college whether they need a stay the night before (then their gender and arrival time), and ask the organizers' own questions.
  - *Setup.* Organizers set this up in the step form (`MemberDetailsConfigEditor` in `StepMemberDetailsAdmin.tsx`). The host college is set in Registration controls.
  - *Shared helpers.* The server sends one flat question list (`member_questions` and `details.questions`). `lib/memberDetails.ts` decides what each member sees (`questionsFor`: audience and `show_if`), drops hidden or blank answers (`cleanAnswers`) and lists missing required ones (`missingAnswers`). `MemberDetailsFields` and `MemberDetailsTable` (`components/hackathons/MemberDetailsFields.tsx`) render the editable and read-only forms for both sides.
  - *Leader.* The leader fills the details on the pay form and can edit them (`saveMyStepDetails`) until the payment is verified.
  - *Organizers.* In the queue, `TeamDetailsEditor` lets them add or correct any team's details at any time (`saveTeamStepDetails`, nothing required). `MemberDetailsSummaryView` shows the counts for paid or verified-only payments, and the "member details" export lists every member.
- **Idea review linked to a round** (`IdeaRoundLinkPanel.tsx` in the Ideas tab, backend `apps/hackathons/idea_round.py`): "Shortlisting round" picks the round idea reviews decide (suggesting the first "Idea review" round). Linking previews how many reviewed ideas are copied, asks, then calls `linkIdeaRound`. Approve = shortlisted, reject = not shortlisted, changes requested or resubmitted = pending. Approvals and rejections reach the team only when that round is published (`result_held` on the team's idea, shown as under review in `IdeaPanel`); changes requested reach it at once. A review that would change a published round or pass its target goes through `withRoundConfirmations`, which asks and repeats the call. The Rounds tab marks the round "Linked to idea review"; editing a result there does not change the idea.
- **Which teams a count includes** (`src/lib/teamCohorts.ts`, mirroring the backend's `apps/hackathons/cohorts.py`): every team is in exactly one group (registered, forming, waitlisted, awaiting payment, withdrawn or disqualified). The Teams tab shows the groups next to "N of M teams" as clickable filters; the Ideas and Projects tabs say "X of Y registered teams without one" and `TeamCoverageNote` names the teams not counted, with a checkbox to also list withdrawn or disqualified teams' rows (`?include_removed=1`, tagged next to the team name); the Overview pipeline notes the same. So the tabs' numbers reconcile with each other.
- **Team Finder tab** (`FinderAdminTab.tsx`, shown when the `team_finder` module is on and the person has the `teams` permission): People / Teams / Requests views with filters (looking, on a team, not listed, waiting 3+ days, free seat, waiting or stuck requests) and search, stats tiles, and the controls: remove a listing (optional reason), place a person on a team (recruiting teams first, then any team with a free seat; the server re-checks everything), stop a team recruiting, close a stuck request, remind people or teams (confirmed first) and export unmatched people or recruiting teams. The list refreshes every 30 seconds and after every action; only the newest response is applied. Backend: `docs/modules/hackathon.md` ("Team finder: organizer side"). The Overview's needs-attention strip also counts join requests stuck for over 48 hours and people who have waited 3+ days while teams have room (both open this tab). Checks: `e2e-audit/finder-flow.mjs` (46 browser checks, desktop and phone), the `FinderAdminTab` / `HackathonOverviewTab` unit tests and the live spec `e2e-live/finder-admin.live.spec.ts` (10 scenarios against the real backend: listing details, stuck requests, placing, removing with a reason, reminders, a full team, permissions, phone).

### Celebrations (frontend)

- **What it is.** A card with a little confetti for a happy moment (welcome, team registered, a teammate joined, shortlisted, a streak...). The server keeps each one on the person's account (`/api/celebrations/`, see the backend `docs/modules/celebrations.md`), so it is shown once, on whichever device they open next.
- **`CelebrationHost`** (`src/components/celebrations/`) is mounted once in `src/app/layout.tsx`. `useCelebrations` (`src/lib/hooks/useCelebrations.ts`) looks for waiting ones when the site opens, on every page change, when the tab comes back, every 30 seconds while the tab is visible and on `requestCelebrationCheck()` (the hackathon dashboard calls it after each of its 15-second refreshes, so a verified payment is celebrated within about 15 seconds). It lines up at most three, shows one at a time (biggest first), marks each **seen the moment it appears** and never shows an id twice in a visit.
- **Where it appears.** A small or medium card floats just under the site navigation (measured when the card shows, so it never covers the menu or the page content). A big one is centred over a soft dimmed backdrop (a tap on the backdrop closes it). Nothing appears on sign-in/sign-up/password pages, the check-in scanner, the hackathon check-in and certificate pages, or while the home opening film plays (`data-intro-cinema`); the celebration waits on the server and is shown on the next normal page.
- **The card** closes on its button, on Escape, on the backdrop (big) or by itself (6, 8 or 11 seconds by size). The wrapper ignores pointer events except for the card and backdrop, is announced politely to screen readers, follows only in-app links and offers "Turn off celebrations". `framer-motion` animates it; for people who ask for less motion it appears at once with a static sparkle line.
- **Confetti and fireworks** (`src/lib/celebrate.ts`): `plan(size, scale)` is a timed list of shots for `canvas-confetti` (loaded only when a celebration is shown). Small is one pop; medium is cannons from both bottom corners plus a burst; big is a finale of cannons and a run of fireworks across the top of the screen over about 3 seconds. Brand colours, 60% size on phones, and nothing at all when the device asks for reduced motion (on Windows that is *Settings > Accessibility > Visual effects > Animation effects*: if confetti seems missing, check it).
- **The choice** is on the account: `CelebrationSettingsCard` on the profile page (a switch) and the card's own "Turn off celebrations". While off, the server creates none.
- **Tests:** `celebrate` (plan and burst), `CelebrationHost` (queue, seen once, close, escape, off, links, placement, quiet routes, intro hold, failures) and `CelebrationSettingsCard`; live: `e2e-live/celebrations.live.spec.ts`.

### Navbars (public and admin)

`Navbar.tsx` is the public bar and `admin/AdminNavbar.tsx` the admin one (`NavbarSwitcher` shows the public bar everywhere except `/admin`, where `AdminGuard` renders the admin bar once it has confirmed the person). Both are a pill nav on wide screens and a burger menu below it (public: under 1024 px, admin: under 1280 px).
- **Tints use the `journey-bg` token, never `bg-[var(--background)]/NN`.** `--background` is a hex colour, so Tailwind cannot apply an alpha to it and the class produced no colour at all: the phone menus and the admin bar were transparent. `journey-bg` is an rgb channel token (`rgb(var(--journey-bg) / <alpha-value>)`), so `bg-journey-bg/90` works in both themes.
- **Current page:** a tab, a dropdown entry and a phone-menu row carry `aria-current="page"` when the route is that page or sits under it (`/hackathons/some-event` keeps Events lit; `/` matches only itself).
- **Keyboard and touch:** a dropdown tab opens on hover, on focus and (touch screens, `hover: none`) on the first tap, and Escape closes dropdowns and the phone menu. The phone menu is a `role="dialog"` with a focus trap (`useFocusTrap`), `aria-controls` from the burger, and a footer (Login and Join, or Back to Main Site) that stays pinned while the list scrolls. Moving to another page closes both.
- **Tap targets** are at least 40 px (44 px for the burger and theme toggle).
- **Phone bar and drawer (`components/nav/`).** Under the desktop breakpoint the bar is 56 px (59 with its hairline), not 72, and carries only the bell, an avatar link to the profile (signed in, from 360 px wide) and the burger; the round theme toggle stays in the bar for signed-out visitors and from tablet width. The burger opens `MobileDrawer`: a 344 px panel sliding in from the right over a dimmed page (pressing the page or Escape closes it), with an identity card, icon rows, the current page highlighted, sections that expand in place (the section you are in opens by itself; each has its own 48 px fold button), and a footer that stays put: `ThemeSegmented` (Light / Dark, written to the same `theme` storage as the round toggle, which follows the `<html>` class) and Sign out, or Login and Join the Club when signed out. The admin drawer shows the person's name, email and role badge, the maintenance count next to Maintenance, Back to Main Site and Sign out. Sign out is `clearAuthSession()` then a push to `/login`, exactly what the profile page does. The drawer owns the focus trap; the bars own Escape and closing on a page change.
- **Pull-cord lamp theme switch (`nav/LampSwitch.tsx`, `lib/theme.ts`).** The public bar's theme control is a lamp hanging from the top edge: lit means light theme, dim means dark. Pull the bead down past 16 px and let go (it stretches up to 34 px, the lamp tilts, then a damped spring brings it back), or tap it, or press Enter or Space: dragging is never the only way. It is one `<button aria-label="Toggle theme" aria-pressed={light}>` with a visually hidden hint, `touch-action: none` so a pull does not scroll the page, and a visible focus ring. The theme is the `dark` class on `<html>`; `lib/theme.ts` (`isDarkTheme`, `setTheme`) reads and writes it and the `theme` storage key for the lamp and the Light/Dark buttons alike, and each watches the class, so they never disagree (including when another tab changes it). With "reduce motion" the theme switches at once and the cord never moves. Where it shows: the `desk` size (68 x 100, bead hanging below the bar) from 1024 px for everyone, signed in or not; the `bar` size (52 x 76) between the logo and the icons on phones from 390 px wide; the big `drawer` size on a long cord at the top of the phone menu (`MobileDrawer`'s `lamp` slot), at every phone width. Narrower than 390 px the bar has no room, so only the drawer's lamp and Light/Dark buttons remain. On phones under 420 px the logo text is a size smaller so it stays on one line beside the lamp. **The switch itself.** `setTheme(dark, origin)` in `lib/theme.ts` takes the position of the bulb; in a browser with view transitions (Chrome, Edge, Safari 18+) the new theme spreads out from that point as a circle (`REVEAL_MS`, 520 ms: the class is changed inside `document.startViewTransition`, then `::view-transition-new(root)` is animated with a growing `clip-path: circle(...)`; `globals.css` turns off the browser's own cross-fade). Anywhere else, or with "reduce motion", with no origin, or while one change is already running, it switches at once. The class and the stored choice are written in every case, so nothing depends on the animation; `isThemeChanging()` makes a second pull wait. A short vibration (10 ms) buzzes on phones that support it (not with reduced motion). The desktop lamp shows a one-time bubble, "Pull to switch the lights", 2.5 s after the page loads for 7 s; using the lamp, or the time running out, stores `lamp-hint-seen` and it never returns. Checks: `lib/__tests__/theme.test.ts` (6 tests with a fake `startViewTransition`),
Checks: `nav/__tests__/LampSwitch.test.tsx` (15 tests; jsdom has no `PointerEvent`, so the test file adds one) and `e2e-audit/lamp-flow.mjs` (41 browser checks: real mouse pulls, taps, keys, reduced motion, remembered choice, desktop and phone, drawer).
- **Account menu (`nav/AccountMenu.tsx`).** Signed-in people get the bell and one account button on the desktop bars instead of a row of pills. It opens a menu with the name, email, a one-click-copy club ID, the role, My profile (plus Admin Room for admins and club leads, Main site in the admin bar), the Light / Dark switch and Sign out (`useSignOut`). Escape closes it and returns focus to the button, arrow keys walk the entries, a press outside or a page change closes it. The first name shows beside the avatar on the public bar, and from 1536 px on the admin bar. `fetchAndSyncCurrentUser` now keeps `club_id` and `membership_status` from the server answer; leaving them out used to wipe the club ID from the stored user after every sync.
- **Events "Next up" card (`nav/NextUpCard.tsx`).** The Events menu widens to show the hackathon worth looking at: one taking registrations (the one closing soonest), else the next to start, with its date in IST, a countdown, teams so far and a Register link. `pickNextUp` is pure. It asks `/hackathons/` once, the first time the menu opens, and never when the hackathons module is off or the request fails. When registration is open and the visitor is signed out, the card says "Sign in to register" and links to `/login?next=/hackathons/<slug>`, so they come straight back after logging in; otherwise it goes to the hackathon page.
- **Admin bar on laptops.** The admin bar now shows from 1024 px, not 1280: from 1024 to 1279 the tabs are icons (each with an `aria-label` and a tooltip, the current one carrying its name), from 1280 they show their names; the burger drawer is for phones and tablets under 1024. Amber dots and counts mark Data Center (maintenance tasks) and Modules / Club IDs (club membership requests waiting, from `membershipApi.queue`, refreshed each minute while the tab is visible and silent when the person may not see the queue).
- **Jump menu (`admin/AdminCommandPalette.tsx`).** Ctrl K (Cmd K on a Mac) or the search button opens a dialog listing every admin page; typing filters (`rankEntries`: every word must match the name, section or description, names starting with the search first), arrows move the highlight, Enter opens the page, Escape closes. It is a combobox: the input keeps focus and `aria-activedescendant` follows the highlight. It also lists the hackathons (`hackathonEntries`): one entry for each, and for the ones not closed a shortcut to Teams, Payments (when fees are on), Check-in, Ideas and Team Finder (each when that module is on), so "hackoverflow pay" opens that hackathon's Payments tab. They come from `/hackathons/`, asked once the first time the menu opens; if that fails the pages still work.
- Checks: `src/components/__tests__/Navbars.test.tsx` (37 tests; its framer-motion mock must hand back the same component for the same tag, or every re-render remounts the subtree and a test that holds an old element sees stale state) and `e2e-audit/navbar-review.mjs` (screenshots and measurements at seven widths).

### Public pages never say how many teams registered

The hackathon page, the cards on `/hackathons` and the navbar's "Next up" card do not show a count of registered teams (organizers still see counts in the admin). Where the count used to be: the hackathon page has an **Event dates** tile (`formatEventDates`: "18 Dec 2026", "18-19 Dec 2026", "30 Nov - 2 Dec 2026"), the card has a **registration line** (`registrationLine`: "Registration closes 30 Nov 2026", "Registration opens 5 Nov 2026" or "Registration closed"), and the Next up card keeps its date and countdown. Both helpers live in `src/lib/eventDates.ts` and use Indian time with fixed formatters, so the server and the browser print the same text. The "Places: N of M left" tile still shows when an organizer sets a team limit; that is about seats, not about who has registered. The public `/hackathons/` API still sends `team_count` and `registered_team_count` (the admin screens read them), so anyone reading the raw response can see them; `e2e-audit/team-count-check.mjs` checks what the pages themselves show.

## Event calendar files, round countdowns and post-event feedback (November 2026)

- **Calendar files (`src/lib/calendar.ts`).** `buildIcs` is the one writer. `hackathonCalendarEvents(hackathon, pageUrl, rounds)` adds the event, its deadlines and each dated round (a round with only an end time becomes a 30-minute entry; an undated round is skipped). `eventCalendarEvents` turns a regular event into one entry (one hour long when the end is missing or before the start) and returns nothing until the event has a date, which is also when the "Add to calendar" button on `EventDetailsStack` is hidden.
- **Round countdown (`src/lib/countdown.ts`).** `roundCountdown` says "Starts in …" for an upcoming round and "Ends in …" for an active one; `RoundsTimeline` re-renders every 30 seconds.
- **Feedback.** The backend (`apps/events/feedback.py`) only lets people who were scanned in leave feedback, and only after the event ended. `src/lib/api/events.ts` wraps the endpoints. `EventFeedbackForm` (attendee, opened from the profile ticket's "Rate this event" button, which needs `event_slug`, `event_ended` and attendance on the registered-event item) shows why feedback is closed, or the form, or the saved answer. `EventFeedbackPanel` (admin, opened from the Feedback button on each event in `EventsHackathonsTab`) shows the average, recommend and response rates, the 1-5 spread, the written answers and the shared `ExportMenu`.

### Event attendance certificates and shared certificate actions

- **Backend** (`apps/events/certificates.py`): a certificate is a signed (event, person) code prefixed `ev.`, nothing stored per person. Organizers release certificates per event (`GET/PUT /events/{slug}/certificates/`); an attendee needs a scanned attendance record.
- **Pages.** `/events/[slug]/certificate` (attendee, reached from the "Certificate" button on the profile ticket once `certificates_released` is true) and the admin `EventCertificatesPanel` (the Certificates button on each event in `EventsHackathonsTab`: release switch, wording, signatory, eligible count, preview).
- **One look, one set of actions.** `CertificateSheet` accepts a hackathon or an event certificate. `CertificateActions` is shared by both certificate pages: print or save as PDF, copy the verification link, and a LinkedIn "Add to profile" link built by `linkedInCertificateUrl`.
- **Public verification.** `/certificates/verify/[code]` now serves both kinds through `lookupCertificate` (`src/lib/certificateVerify.ts`, which routes on the `ev.` prefix and is cached per request). `generateMetadata` and `opengraph-image.tsx` use the same lookup so a shared link previews as "Name, type, event" instead of a generic card.

### Cancelling an event registration

- A member cancels from the profile's registered-event ticket (`EventTicket` in `src/app/profile/page.tsx`): the red "Cancel registration" button appears while the event has an `event_slug` and `event_started` is false, asks for confirmation with `useConfirmDialog`, then calls `eventRegistrationApi.cancel` (`DELETE /events/{slug}/my-registration/`).
- The server deletes the registration response (which frees the seat and allows registering again), refuses with 409 once the event has started or the person was checked in, and writes an audit entry. On success the ticket is removed from the list and `events_registered_count` drops by one. The frontend never decides eligibility on its own; the button is only a convenience.

### Event reminders and notification preferences

- The server (`manage.py send_event_reminders`, hourly cron) puts a reminder in the notification bell a day and an hour before an event the person registered for, and emails it unless they turned that off. Reminders are ordinary notifications in the `EVENT` category linking to `/events/{slug}`, so `NotificationBell` needs no change.
- `NotificationPreferencesCard` (profile page, below `CelebrationSettingsCard`) is the one switch the member controls: "Email me before events". It loads and saves through `notificationsApi.preferences` / `setEventReminderEmails` (`GET/PATCH /notifications/preferences/`) so the choice follows the account; the card hides itself when the choice cannot be loaded.

### One "My Events" list on the profile (Upcoming / Past)

- **Data.** The profile payload's registered events now carry the event's `start_time` / `end_time` (plus the earlier `event_slug`, `event_started`, `event_ended`, `certificates_released`), and `/hackathons/my-teams/` carries `hackathon_start` / `hackathon_end`.
- **Logic (`src/lib/myEvents.ts`).** `organizeMyEvents(registrations, teams, now)` returns `{ upcoming, past, forms }`. An entry is Past when it has ended (its end, or an hour after its start when only that is known), when the server says the event ended, or when a hackathon team was withdrawn or disqualified. Upcoming is soonest first with undated entries last; Past is most recently finished first. Registrations without an `event_slug` are plain forms: no date, so they stay in their own group.
- **UI.** `MyEventsSection` (`src/components/profile/`) shows invites, the Upcoming / Past tabs (arrow keys switch them; it opens on Past when nothing is coming up), then the Forms group. Events render as `EventTicket` and hackathon teams as `HackathonTeamCard` (`src/components/hackathons/MyHackathonCards.tsx`). This replaced the separate "My Enrolled Events" section and `MyHackathonsPanel`; `EventTicket` and the focus ring moved out of `profile/page.tsx`.

### Event cards, the event page and the phone menu (November 2026)

- **One availability answer (`src/lib/eventListing.ts`).** `eventAvailability(event)` says whether people can register right now (`OPEN`, `FULL`, `CLOSED`, `NOT_YET_OPEN`, `ENDED`) with the chip label and colours, and whether the event is filling fast (15% of seats or fewer). `seatsLeft`, `registrationWindowLine`, `eventPoster` (only a safe address) and the IST formatters live there too, so the card and the page cannot disagree. `EventRegisterButton` (`size="card"` or `"panel"`) is the one register control: one-click for quick events, the form otherwise, and the reason when nobody can.
- **Event cards are built like the hackathon cards** (`components/EventCard.tsx`): a poster cover with a status chip, the category and title on it, the description, a "When / Where" timeline, seats and the registration window, then Details and Register. They use the same `useScrollEntrance` sequence (`coverWipe`, `popIn`, `riseFromMask`, `fadeIn`, `drawTimeline`, `footerRise`) and the same 0.15 s inner delay after `CardGrid`'s rise, with `ec-` class names. A click anywhere on the card goes to the event's page.
- **The event page (`app/events/[slug]/page.tsx` + `events/EventDetailClient.tsx`)** replaced the stacked pop-up (`EventsBrowser` no longer opens a dialog; `EventDetailsStack`, `StackDetailsDialog` and `StackCards` were deleted). It has the poster, a header with the facts (date, time in IST, venue, seats), a registration panel (seats left with a bar, the window, the register control, Add to calendar, Share) that stays in view on desktop and comes before About on a phone, About rendered from Markdown, and up to three other events. The server page sets Open Graph and Twitter metadata from the poster.
- **The phone menu has one theme control: the lamp.** The Light / Dark buttons were removed from the public menu footer (the signed-in account menu and the admin menus keep theirs). The small lamp stays in the bar from 390px up, and the big lamp in the menu is the switch for narrower phones.


### Listings by time, a lone card, and withdrawal controls (November 2026)

- **Listings are split by when things happen (`lib/eventListing.ts`).** `listingPhase(start, end)` says LIVE, UPCOMING or PAST (undated is ahead; a start with no end lasts an hour), and `splitByPhase` sorts a list into `live`, `upcoming` (soonest first, undated last) and `past` (latest first). `PhasedListing` (`components/ui/`) shows "Happening now (n)", "Upcoming events (n)" and a collapsed "Past events (n)" button, so a finished event never sits under an Upcoming heading or inflates its count. `/events` uses `EventsListing` and `/hackathons` uses `HackathonsListing` (both fed by the server page, so the split uses one clock). Event cards and hackathon cards show "Event ended" / "Ended" and offer no registration for something that is over.
- **Cards fit how many there are (`ListingGrid`).** Three or more fill a three-column grid; two share the middle of the row; one is shown **wide**, poster beside the details (`layout="wide"` on `EventCard` and `HackathonCard`, from the medium breakpoint up).
- **Withdrawal controls.** Events: the admin event form has "Let registered people cancel" and "Stop cancellations N hours before the start"; the member's ticket shows "You can cancel until ..." or why the button is gone (`registered_events[].cancellation`). Hackathons: Settings has "Withdrawing a team" (Instant, Needs approval, Locked, plus a deadline); the team dashboard disables **Withdraw team** with the server's reason, shows when withdrawals close, and the dialog's wording follows `withdrawal_window.needs_approval`. The server enforces all of it; the frontend only reflects it.
