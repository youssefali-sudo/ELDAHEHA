# ELDAHEHA Android

The Android shell uses Capacitor to package the shared web client.

Build on a machine with Node.js LTS, Android Studio, and a supported Android SDK:
1. Run `npm install` in `frontend/`.
2. Run `npm run android:add` once to create the native Android project.
3. Run `npm run android:sync` after web changes.
4. Open the project with `npm run android:open`.
5. Build and test a debug APK from Android Studio; create a release APK/AAB only with a publisher-managed signing key.

Do not commit keystores, signing passwords, API secrets, or generated release credentials.
