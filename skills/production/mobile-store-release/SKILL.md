---
name: mobile-store-release
description: Prepares a mobile game for Google Play and the Apple App Store - Android App Bundles, upload keys and Play App Signing, target API level, Play Console testing tracks; iOS Xcode archives, TestFlight, the privacy manifest and App Review guideline checks; icon and splash sizes; age ratings and store forms - with every submission left to the developer. Use when the user says "publish to Google Play", "release on the App Store", "build an AAB", "keystore", "target API level", "TestFlight", "privacy manifest", "app icon sizes", "age rating" or "my app was rejected".
---

# Mobile store release

Both stores want the same things in different shapes: a signed build in their format, built against a recent SDK, plus
store forms (privacy, ratings, listing) that honestly describe the game. The agent prepares builds, signing
configuration (without committing secrets), icons, listing drafts and checklists. The developer creates the store
accounts, keeps the keys, fills and submits the store forms, uploads or approves uploads, and presses release, because
those steps commit their account, legal statements and money.

## Check first

- Engine and its mobile export path (Godot export templates, Unity Android/iOS build support, a web wrapper like
  Capacitor). Read the engine version's docs for which Android target API and Xcode version it supports; an old engine
  may not reach the store minimums below.
- Developer accounts: a Google Play Console account and/or an Apple Developer Program membership. Both are paid and
  registered by the developer; ask which exist.
- Store requirements change every year. Checked in December 2026:
  - Google Play: new apps and updates for phones/tablets must target Android 16 (API level 36) from 31 August 2026
    (extension possible to 1 November 2026); existing apps must target API 35+ to stay visible to users on newer
    Android versions.
  - Apple: uploads must be built with Xcode 26 or later and the iOS/iPadOS 26 SDK from 28 April 2026; from
    9 September 2026, iOS/iPadOS apps must target iOS 13 or later.
  - Apple age ratings moved to the 4+, 9+, 13+, 16+, 18+ system; the updated questions had to be answered by
    31 January 2026.
  Tell the developer to re-check Play Console's target API page, Apple's upcoming requirements page and the App Review
  Guidelines before each submission.
- Load `save-systems` (cloud/backup behaviour), `playtesting` (TestFlight and closed tests), and the engine skill for
  touch input and safe areas.

## Playbook

### Android

#### 1. Build an Android App Bundle (AAB)

- New apps on Google Play are uploaded as `.aab`; Play generates device-specific APKs. Keep APK builds for local and
  sideload testing.
- Set in the engine's export settings or `build.gradle`: `applicationId` (permanent once published), `versionCode`
  (integer, must increase on every upload), `versionName` (shown to players), `minSdk`, `targetSdk` (see Check first).
- Supported ABIs: `arm64-v8a` is required for 64-bit; include `armeabi-v7a` only if the audience has older devices.
- Large games: Play limits the base download size; use Play Asset Delivery (asset packs) for big content. Check the
  current size limits in the Play Console help.

#### 2. Keys and Play App Signing

- Play App Signing is standard: Google holds the **app signing key**; the developer signs uploads with an **upload
  key**. A lost upload key can be reset through Play Console support; a lost self-managed app signing key cannot.
- The developer generates the upload key on their machine (the agent can provide the command):

```sh
keytool -genkeypair -v -keystore upload-keystore.jks -alias upload \
        -keyalg RSA -keysize 2048 -validity 10000
```

- Keep the keystore and passwords out of the repository. Reference them through environment variables or a local,
  git-ignored properties file:

```properties
# keystore.properties (git-ignored; the developer fills it)
storeFile=/secure/path/upload-keystore.jks
storePassword=<from developer>
keyAlias=upload
keyPassword=<from developer>
```

- Add `*.jks`, `*.keystore` and `keystore.properties` to `.gitignore` before the first commit that touches signing.
  Tell the developer to back up the keystore in two safe places.

#### 3. Play Console tracks

| Track | Who | Use |
|---|---|---|
| Internal testing | Up to 100 testers by email list | Fast smoke tests, usually available within minutes |
| Closed testing | Invited lists or groups | Real playtests; required before production for new personal accounts |
| Open testing | Anyone who opts in from the store page | Public beta |
| Production | Everyone | Staged rollout by percentage |

- Personal developer accounts created after 13 November 2023 must run a closed test with at least 12 testers opted in
  for the preceding 14 consecutive days before applying for production access. Plan two-plus weeks for this.
- Use staged rollouts for production updates (for example 10% then 50% then 100%) and watch crash rates in Android
  vitals before widening.
- The developer uploads (or approves an upload from CI), writes release notes, and starts each rollout.

#### 4. Play listing and forms (developer fills; agent drafts)

- App icon 512 x 512 PNG (32-bit), feature graphic 1024 x 500, phone screenshots (and tablet screenshots if the game
  supports tablets). Check the current listing asset specs.
- Short description (80 characters) and full description.
- Data safety form: what data the game and every SDK (ads, analytics, crash reporting) collect and share. Draft it
  from an inventory of the SDKs actually in the build.
- Content rating questionnaire (IARC), target audience and content (if children are in the audience, Families policy
  applies), privacy policy URL, ads declaration.

### iOS

#### 5. Xcode project and archive

- Bundle identifier (permanent), version (`CFBundleShortVersionString`, shown to players) and build number
  (`CFBundleVersion`, must increase for each upload of the same version).
- Signing: "Automatically manage signing" with the developer's team is simplest. Certificates and provisioning
  profiles belong to the developer's account; do not commit exported certificates or `.p12` files.
- Set the deployment target (see Check first) and test on the oldest device you support.
- Archive: Product > Archive in Xcode, then in the Organizer choose Distribute App > App Store Connect. The upload is
  the developer's action. CI can use `xcodebuild archive` and `xcodebuild -exportArchive` with an
  `ExportOptions.plist`, with credentials the developer manages.

#### 6. Privacy manifest and privacy answers

- Include `PrivacyInfo.xcprivacy` in the app target. It declares tracking, collected data types, tracking domains and
  the reasons for using "required reason" APIs (for example file timestamps, system boot time, disk space,
  `UserDefaults`). Engines and many SDKs call these APIs; a missing reason triggers an upload warning or rejection.
- Third-party SDKs on Apple's commonly used SDK list must ship their own privacy manifests and signatures; update SDKs
  that do not.
- The App Privacy section in App Store Connect ("privacy nutrition label") must match what the game and its SDKs
  actually collect. If the game tracks users across apps for ads, App Tracking Transparency permission is required
  before tracking.

#### 7. TestFlight

- Internal testers: up to 100 members of the developer's App Store Connect team; builds are available once processed.
- External testers: up to 10,000 by email or public link; the first build of a version needs Beta App Review.
- Builds expire after 90 days. Ask testers to send feedback through TestFlight (screenshots are attached).

#### 8. App Review checks before submitting

Common rejection causes for games (read the current App Review Guidelines in full before submitting):
- Crashes or placeholder content; broken links; features that need a login with no demo account in the review notes.
- Digital goods or currency sold without In-App Purchase; loot boxes without disclosed odds.
- Missing account deletion when the game lets players create an account.
- Metadata that does not match the game (screenshots of features not in the build).
- Privacy label or privacy manifest that does not match the SDKs in the build.
- Requesting permissions (camera, microphone, tracking) without a clear purpose string or need.
Write review notes for the developer: how to reach key features, test account details provided by the developer.

### Both stores

#### 9. Icons and splash screens

| Item | Size |
|---|---|
| iOS app icon | 1024 x 1024 PNG source, no transparency; Xcode generates the rest (newer Xcode versions also accept layered icons; check the current Human Interface Guidelines) |
| App Store screenshots | Required set for the largest iPhone (and iPad if supported); check current sizes in App Store Connect help |
| Android adaptive icon | Foreground and background layers of 108 x 108 dp; keep the logo inside the central 66 dp safe zone |
| Android legacy/round icon | 48 dp base (mdpi 48 px up to xxxhdpi 192 px) |
| Play Store icon | 512 x 512 PNG |
| Android splash (12+) | System splash: app icon centred on a solid colour via the SplashScreen API; icon art within the central circle (about two-thirds of the 240 dp icon) |
| iOS launch screen | A launch storyboard (static images are not accepted as the launch screen) |

- Keep the engine's own splash short or remove it where the licence allows; first frame to gameplay quickly.
- Respect safe areas (notches, home indicator, rounded corners) in the game's UI; test on devices with them.

#### 10. Age ratings

- Google Play: answer the IARC questionnaire honestly; ratings are issued for each region (ESRB, PEGI, USK and so on).
- Apple: answer the age rating questions in App Store Connect; the result is 4+, 9+, 13+, 16+ or 18+.
- Answers must cover user-generated content, chat, ads, gambling-like mechanics and in-app purchases. Changing the
  game's content means updating the answers.

#### 11. Submission checklist (developer submits)

- [ ] Release build signed with the upload key (Android) / distribution signing (iOS); version numbers increased.
- [ ] Target SDK / Xcode version meet the store minimums in effect on the submission date.
- [ ] Tested on a low-end Android device, a recent Android device, and the oldest and newest supported iPhone.
- [ ] Data safety form / App Privacy answers and `PrivacyInfo.xcprivacy` match the SDK inventory.
- [ ] Listing text, icons, screenshots and ratings answers are ready.
- [ ] Stop and ask the developer to upload, complete the forms, submit for review and choose the release timing.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Play rejects the upload: target API too low | Old `targetSdk` or engine version | Raise `targetSdk`; update the engine if it cannot reach the level |
| "Version code already used" | `versionCode` not increased | Increase on every upload; derive it in CI |
| Keystore lost or leaked | Keystore committed or kept on one laptop | Play App Signing, git-ignore keys, two backups |
| Cannot apply for production on Play | Closed test rule not met | 12+ testers opted in for 14 consecutive days |
| iOS upload warning about required reason APIs | Missing or incomplete privacy manifest | Add `PrivacyInfo.xcprivacy`; update SDKs |
| App Review rejection for purchases | Digital goods sold outside In-App Purchase | Use the store's in-app purchase system |
| Icon has black corners or a white square | Transparency or wrong safe zone | iOS icon without alpha; adaptive icon art in the safe zone |
| UI hidden under the notch | Safe areas ignored | Anchor UI to safe areas; test on notched devices |

## Done when

- [ ] Android: a signed AAB builds with the current target API; keys are git-ignored and the developer has backups.
- [ ] iOS: an archive builds with the required Xcode/SDK; `PrivacyInfo.xcprivacy` is present and accurate.
- [ ] Icons, splash/launch screens and safe areas are correct on real devices.
- [ ] Listing text, privacy/data safety drafts and age rating answers are drafted from the real SDK inventory.
- [ ] Internal/TestFlight testing has been run, and the closed-test rule is planned for new Play accounts.
- [ ] Every account, form, upload, submission and release step is listed as the developer's action.
