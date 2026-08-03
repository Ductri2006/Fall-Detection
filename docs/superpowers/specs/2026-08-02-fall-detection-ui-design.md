# Fall Detection Flutter UI Design

Date: 2026-08-02
Status: Approved for implementation planning
Repository: Ductri2006/Fall-Detection

## 1. Summary

Build a Flutter companion app for family members monitoring cameras and fall-detection alerts. This phase is UI/UX only: every screen runs with mock data and a repository boundary that can later be replaced by FastAPI, WebSocket, FCM and MJPEG implementations without changing the screens.

The approved visual direction is Warm Guardian: warm off-white surfaces, generous spacing, solid readable materials and reassuring hierarchy. The visual direction changes surface treatment only. Screen structure, copy, status semantics, navigation and alert behavior are fixed by this document.

The highest-risk workflow is an active alert. The app must distinguish a new pending alert from an escalated needs-help alert and record the user's classification and contact actions for research metrics.

## 2. Scope

### In scope

- Link household UI with phone/OTP and QR alternatives.
- Home dashboard with alert banner, camera health summary and camera grid.
- Camera list with restricted-zone badge and offline state.
- Live View with mock video/snapshot, connection states and Decision Cards.
- Event history with area/time filters and status badges.
- Event detail with snapshot, confidence, audit trail and actions.
- Settings with family members, zone notification switches, Telegram connection and logout confirmation.
- Material 3 theme, responsive layouts, accessibility semantics and reduced-motion behavior.
- Mock repositories, mock data, provider state and tests for the main workflow.

### Out of scope for this phase

- Real FastAPI/Dio requests.
- WebSocket connection and server reconciliation.
- FCM/local notification registration.
- Real MJPEG stream.
- Automatic calls or direct-call permissions.
- AI pipeline changes or research dashboard implementation.

## 3. Non-negotiable product rules

- Use Material 3 and Flutter null-safety.
- Body text is at least 16sp; supporting text is at least 13sp, with 14sp preferred for accessibility.
- Touch targets are at least 48dp; emergency actions use 52-56dp where practical.
- Status is never communicated by color alone. Every status includes text, icon and color.
- Red is reserved for an active incident or escalation, never for normal navigation or ordinary offline state.
- No blinking, infinite pulsing, confetti, or decorative motion that competes with an alert.
- The Home alert banner has two content states: pending and needsHelp.
- The Home camera health summary must name every offline camera and its zone (for example, '1 camera mất kết nối — Cầu thang'), not only show a count. High-risk zones must remain visible in this summary.
- Offline cameras show explicit 'Mất kết nối' text and a gray status marker; they never show a green success check.
- confidence is secondary information. Area, time and next action have visual priority.

## 4. Architecture

Use a shallow feature-first layout:

~~~text
lib/
├── main.dart
├── app/
│   ├── app.dart
│   └── router/app_router.dart
├── core/
│   ├── theme/
│   ├── constants/
│   ├── errors/
│   └── widgets/
└── features/
    ├── household/
    ├── home/
    ├── cameras/
    ├── events/
    └── settings/
~~~

Use flutter_riverpod without code generation. Widgets read domain models and derived providers; they do not parse JSON or call Dio.

Initial runtime packages are flutter_riverpod, go_router, intl and url_launcher. Do not add Dio, WebSocket, Firebase, local-notification or MJPEG packages until their implementations are in scope.

The canonical event stream is exposed by EventController/repository. Screens consume derived providers rather than accumulating view logic in the controller:

- activeEventsProvider: active needsHelp events first, then pending events by recency.
- eventHistoryProvider: filtered, resolved and active history rows for the History screen.
- eventByIdProvider: one event by route ID for Detail and Live View.
- pendingEventForCameraProvider: the newest pending event for a camera when Home opens Live View.

### Navigation

Use go_router with a StatefulShellRoute.indexedStack:

~~~text
/link-household
StatefulShellRoute
├── /home
├── /cameras
├── /events
└── /settings
/cameras/:id/live
/events/:id
~~~

Live View and Event Detail are on the root navigator outside the shell, so bottom navigation is not shown. A Live View opened from Home carries both cameraId and eventId in URI query/path data. Push-notification mock navigation carries only eventId and can recreate the detail screen from the URI.

### Repository boundary

Required interfaces:

- CameraRepository: watch/list cameras, fetch by ID, expose mock connection state.
- EventRepository: watch raw event list, fetch by ID, perform atomic status/action mutations.
- HouseholdRepository: link household, read members/preferences, update zone notification preferences.
- EmergencyContactLauncher: open tel: URI only after an explicit user tap; never auto-call.

The mock implementations may simulate loading, empty, error and success states. The later HTTP/WebSocket implementations must preserve these interfaces.

## 5. Event state and audit model

### Status enum

~~~text
pending        New verified alert waiting for a family member to inspect.
needsHelp      Family member classified a real event that requires support.
confirmedSafe  Family member confirmed the person is safe; terminal for normal flow.
falseAlarm     Family member classified the detection as incorrect; terminal for normal flow.
~~~

Normal transitions:

~~~text
pending ──> confirmedSafe
   │
   ├──────> falseAlarm
   │
   └──────> needsHelp ──> confirmedSafe
~~~

pending to needsHelp is committed only when the user selects a contact in the emergency sheet. Opening or dismissing the sheet does not mutate the event. needsHelp to confirmedSafe requires a separate action labelled 'Đã hỗ trợ xong — người thân an toàn'; opening the dialer or recording contact outcome does not resolve the event.

### Event action audit

Keep the current event status and audit actions separate, but write them atomically when a status changes.

FallEvent removes the old acknowledgedBy field. The responsible user and resolution time are derived from the latest status-changing audit action, avoiding duplicated state. HouseholdMember adds phoneNumber and canReceiveEmergencyCalls so the emergency sheet can list callable members and exclude the current user or members without a usable number.

~~~dart
class FallEventAction {
  final String actionId;
  final String eventId;
  final FallEventActionType type;
  final String actorId;
  final DateTime timestamp;
  final String? contactTarget; // member ID or '115'
  final ContactOutcome? contactOutcome; // reached | notReached
}
~~~

Action types include:

- markedNeedsHelp: written once, at the first pending to needsHelp transition only.
- contactSelected: written for every selected family member or 115, including later attempts while already needsHelp.
- dialerOpened: written after url_launcher hands off to the platform dialer.
- contactOutcomeRecorded: written when the user reports reached/not reached after returning to the app.
- confirmedSafe: written for a status transition.
- falseAlarm: written for a status transition.
- undidDirectConfirmedSafe: written only for the direct pending-to-safe undo path.

Each status mutation is a single repository operation that persists the new event status and its corresponding action together. There must be no code path that updates FallEvent.status without the matching audit action.

The repository should expose intent-specific methods rather than a generic setStatus:

~~~text
confirmSafeFromPending(eventId, actorId)
markNeedsHelpAndSelectContact(eventId, actorId, target)
markFalseAlarm(eventId, actorId)
confirmSafeAfterHelp(eventId, actorId)
recordContactSelected(eventId, actorId, target)
recordDialerOpened(eventId, actorId, target)
recordContactOutcome(eventId, actorId, target, outcome)
undoDirectConfirmedSafe(eventId, actorId)
~~~

### Undo rule

The snackbar 'Đã đóng cảnh báo — Hoàn tác' lasts about 3.5 seconds only for the direct pending to confirmedSafe action. It is not shown after needsHelp to confirmedSafe, because that workflow has already involved an escalation/contact decision. The direct undo must be an explicit repository method and must create an audit action.

### Contact flow

1. Tap the full Cần trợ giúp Decision Card.
2. The bottom sheet lists every eligible household member and a separate Gọi 115 row.
3. Tapping any member or 115 records contactSelected and opens tel: through url_launcher.
4. The event becomes needsHelp only once, on the first contact selection; later selections do not repeat markedNeedsHelp.
5. On returning to the app, ask whether contact was reached. This is user-reported telemetry, not a claim that the platform can detect call completion.
6. Chưa liên hệ được records the audit action and keeps needsHelp, allowing another contact attempt.
7. Đã hỗ trợ xong — người thân an toàn transitions to confirmedSafe without Undo.
8. Dismissing the sheet before selecting a contact leaves the event pending and the Decision Cards visible.

The first contact selection is one repository transaction that writes the needsHelp status, markedNeedsHelp and contactSelected together. Later contact selections write contactSelected only and do not touch status.

The user-response metric is derived from action timestamps (needsHelpAt, contactSelected, dialerOpenedAt, contactOutcome, outcomeConfirmedAt) and is kept separate from AI pipeline latency metrics in the research report.

## 6. Design tokens

### Color roles

~~~text
primaryTeal      #0D9488
primaryAction    #0F766E
canvas            #F8FAFC (Warm Guardian shell may use #FBFAF6)
surface           #FFFFFF
textPrimary       #0F172A
textSecondary     #64748B

redSurfacePending #FFF7F7
redSurfaceHelp    #FEE2E2
redInk            #991B1B
redAccent         #DC2626

amberSurface      #FEF3C7
amberInk          #92400E
amberAccent       #B45309

greenSurface      #DCFCE7
greenInk          #166534
greenAccent       #15803D

graySurface       #E2E8F0
grayInk           #475569
grayAccent        #64748B
grayMuted         #94A3B8
~~~

### Accent usage rule

amberAccent, greenAccent, grayAccent and redAccent default to borders, icons and status markers. Only redAccent is approved as a filled background with white text (4.83:1). The other three accents must not be used as backgrounds containing text unless a separate contrast check is performed for that exact foreground/background pair.

grayMuted is limited to disabled visuals, low-priority thumbnail treatment and non-semantic decoration. It must not be the only signal for offline status.

### Contrast checks recorded

- redAccent on redSurfacePending: 4.58:1.
- redAccent on redSurfaceHelp: 3.95:1.
- redInk on the two red surfaces: 7.87:1 and 6.80:1.
- amberInk on amberSurface: 6.37:1.
- amberAccent on amberSurface: 4.51:1.
- greenInk on greenSurface: 6.49:1.
- greenAccent on greenSurface: 4.57:1.
- grayInk on graySurface: 6.15:1.
- grayAccent on graySurface: 3.86:1.

The Warm Guardian alert uses a 6px redAccent left border and a restrained shadow so the pending surface remains distinct from the warm shell without changing the content structure.

primaryTeal is a brand/accent color and is not approved as a filled button with white body text. Filled primary buttons use primaryAction with white text (5.47:1); primaryTeal remains available for non-text accents and large graphical elements.

### Typography, spacing and shape

- Use platform system font (Roboto on Android, San Francisco on iOS).
- Body 16sp / 400; screen title 22sp / 600; card title 16sp / 600; supporting text 13-14sp / 400.
- Use 8dp spacing steps: 8, 16, 24, 32.
- Default cards use 16dp radius and light elevation. Warm Guardian may use 20-22dp radius for supportive surfaces, but alert boundaries remain explicit.
- Primary actions are at least 48dp high; emergency actions are 52-56dp high.

## 7. Screen design

### Link Household

Show app identity, phone number input, OTP action and QR alternative. Validate inline, show loading on OTP request and an accessible error for invalid numbers. The screen must remain usable at large text scale and when the keyboard is open.

### Home

Order content by urgency:

1. Household app bar and notification badge.
2. Active alert banner, when the newest event is pending or needsHelp.
3. Camera health summary ('3/4 camera hoạt động', '1 camera mất kết nối — Cầu thang').
4. Two-column camera grid when width/text scale permits; collapse to one column on narrow screens or large text scale.
5. Link to all cameras and the four-tab bottom navigation.

pending copy: **Phát hiện té ngã tại {zone}** / **Kiểm tra ngay**.

needsHelp copy: **Đang cần hỗ trợ tại {zone}** / **Xử lý khẩn cấp**. Keep this above pending alerts if multiple active events exist.

### Camera List

Reuse camera cards. Show Khu vực nguy hiểm when applicable, explicit online/offline copy and the latest snapshot time. Empty state explains how to contact the technical team.

### Live View

Show back navigation, alert strip, 16:9 mock stream/snapshot, connection status and the three vertically stacked Decision Cards:

- Cần trợ giúp: full card is tappable and opens the emergency bottom sheet; it does not call or mutate on sheet open.
- Người thân an toàn: direct pending path commits confirmedSafe and shows the 3.5-second Undo snackbar.
- Đây là báo giả: commits falseAlarm and records the research-relevant classification.

When the event is needsHelp, replace the cards with the active escalation status and the separate Đã hỗ trợ xong — người thân an toàn action. No infinite animation is used.

### Event History

Provide area and time filters. Each list item shows snapshot, zone, exact/relative time and a status badge:

- pending: Đang chờ kiểm tra, amber surface/ink in the History list. This is intentional: Home uses red for a pending active-alert banner because the user must notice it immediately, while History uses amber to distinguish an unresolved queue item from an escalated needsHelp incident. The semantic label and icon remain the same in both contexts.
- needsHelp: Cần trợ giúp, red surface/ink.
- confirmedSafe: Đã xác nhận an toàn, green surface/ink.
- falseAlarm: Báo giả, gray surface/ink.

The false-alarm rate is computed from resolved events only: falseAlarm / (falseAlarm + confirmedSafe). If there are no resolved events, show Chưa đủ dữ liệu, not 0%.

### Event Detail

Show snapshot with timestamp, zone, verification state and confidence as secondary information. Reuse the same status/action language as Live View. Display a compact audit trail so a user can see who classified the event and which contacts were selected.

The pending badge in Event Detail uses amber surface/ink, matching History because Detail is a review/reference context rather than an urgent Home banner. needsHelp remains red, confirmedSafe remains green and falseAlarm remains gray.

### Settings

Show family members, invite action, per-zone notification switches, Telegram connection guidance and logout confirmation. The emergency contact sheet lists all eligible members rather than forcing a single configured contact.

## 8. Motion and feedback

- Button press feedback: scale 0.97-0.98, 100-140ms, on press-down.
- Bottom sheet: 200-250ms ease-out, no bounce.
- Alert state removal/update: 180-220ms crossfade; never block the action while animating.
- Direct-safe Undo snackbar: immediate state feedback plus a single light haptic where available.
- Needs-help escalation: one meaningful warning haptic on commit; no repeating vibration or banner pulse.
- Reduced motion replaces position/spring movement with a short opacity crossfade.
- Tab switching is instant or nearly instant because it is frequent.

## 9. Loading, error, empty and offline states

- Camera List: loading skeleton, retryable error, no-camera empty state and per-card offline state.
- Event History: loading state, filter-aware empty state and repository error with retry.
- Live View offline: show the latest snapshot timestamp and Mất kết nối; never leave the user at an indefinite spinner.
- Acknowledge/mutation error: leave the event in its previous state, show retry feedback and do not fabricate a successful audit action.
- Image errors use a local placeholder and a semantic description.

## 10. Accessibility and responsive behavior

- Test text scale at 1.0, 1.3 and 2.0.
- Support widths from 320dp phones through tablets. Use one camera column when available content width is below 400dp (screenWidth < 432dp with 16dp margins) or when text scale > 1.5 requires it; use 2 columns at wider breakpoints.
- Give every status icon, dot, badge, snapshot and icon button a semantic label.
- Use text + icon + color for all state badges.
- Keep focus on a bottom-sheet heading when it opens; return focus to the updated status card after a mutation.
- Never make swipe or color the only way to resolve or understand an alert.
- Respect safe areas, rotation, keyboard insets and platform accessibility settings.

## 11. Mock data and test plan

Mock data contains at least 4-5 cameras across zones, at least one offline camera, and 6-8 events covering all four statuses. Use local placeholder assets so the demo does not depend on network images.

Tests:

- Model enum parsing and repository mock behavior.
- Atomic status + audit writes for every status mutation.
- markedNeedsHelp is written once; later contact attempts write only contact actions.
- Closing the emergency sheet without contact leaves pending.
- Direct safe path exposes Undo; needs-help resolution does not.
- Chưa liên hệ được leaves needsHelp and permits another contact.
- Home pending/needsHelp banners, offline camera warning and derived providers.
- Loading/error/empty states, router deep links and shell navigation.
- Main integration path: Home -> Live View -> direct safe or emergency flow -> consistent Home/History/Detail state.
- Golden checks at 320x568, 390x844 and a tablet viewport when practical.

## 12. Implementation ownership

After the implementation plan is approved, keep file ownership separate:

1. Foundation: Flutter scaffold, dependencies, theme tokens, models, repository contracts and router shell.
2. Camera feature: camera models/repository adapter, cards, list and Live View frame.
3. Event feature: event models/actions, canonical repository/controller, Decision Cards, history/detail and tests.
4. Household/settings: link screen, member/preferences UI, settings and logout flow.
5. Home/integration: Home dashboard, derived providers, mock notification deep link and shell wiring.
6. QA/reporting: responsive/semantics tests, flutter analyze, flutter test and BAO_CAO_UI.md.

No two agents should edit pubspec.yaml, router wiring or the canonical event controller simultaneously.

## 13. Assumptions

- FallEvent.timestamp represents the detected event time; action timestamps represent user response history.
- actorId is the canonical household member ID. Display names are resolved from household data.
- The backend will eventually persist the audit trail and reject stale/conflicting mutations; the mock repository simulates the same atomic contract.
- The app does not claim to know whether a real call connected. dialerOpened is platform handoff telemetry; contact outcome is explicitly user-reported.
- During the mock UI phase, the notification badge counts active pending + needsHelp events because the current contract has no readAt field. A backend read-state field may replace this derived count later.
- The empty repository is initialized locally with origin set to https://github.com/Ductri2006/Fall-Detection.git.
