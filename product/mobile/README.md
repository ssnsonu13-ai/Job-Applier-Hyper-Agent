# Hyper Agent for Android and iOS

These native clients open the same private workspace as the web app. A change saved on your phone is available from your computer when you open the same server and refresh. Android uses WebView, iOS uses WKWebView. Each client supplies a native connection screen, navigation, an operating-system file picker and a way to clear the saved sign-in.

## Connect a phone

1. Start the [web service](../README.md) on a host the phone can reach. Put it behind a trusted HTTPS endpoint on its own hostname. Keep the app private and require sign-in. A private VPN with HTTPS is a good option. Never serve the repository or point the app at a GitHub link.
2. Open your server on the phone in its normal browser. Check the certificate, exact host and sign-in screen. A laptop's localhost address points to the phone itself when used on a phone.
3. Build and install the client below, then open **Hyper Agent**. Enter only the server address, such as `https://jobs.example.com` or `https://jobs.example.com:8443`. Omit paths, usernames, passwords, tokens and query parameters.
4. Sign in on the workspace page. Your browser sign-in and app sign-in are separate. The native settings store only the server address. The embedded browser maintains its session with the server.
5. Use **Menu** to reload or forget a workspace. To end your server session, sign out before forgetting the address. Files you chose to export stay where you saved them.

The phone needs a network connection to the private host. These clients leave scanning and other background work to the server. Changing or closing the app does not switch off the server.

## Use the Android test download

For a local test on your own Android device, download **HyperAgent-debug.apk** from a source you trust. In the repository, open the latest successful **Package HyperAgent** run under **Actions** and extract the **HyperAgent-Android-test** ZIP to get the APK. Install the APK on your test device, then connect to the same HTTPS host described above. Only allow installation from a trusted source and turn off that permission afterwards. Keep device protection enabled. A hosted runner generates a temporary debug key. A future build signed with a different key may require uninstalling the test app first. Your server keeps the application data.

To use an iPhone without building a signed client, open your private HTTPS app in Safari and choose **Share → Add to Home Screen**. The app needs the server online.

## Android phone or emulator

Use a JDK 17 installation, Android SDK Platform 35, Build Tools 35.0.0 and Gradle 8.11.1. The [Android Gradle plugin](https://developer.android.com/build/releases/agp-8-9-0-release-notes) is pinned in the single-module project. The client supports Android 8.0 or newer. Keep Android System WebView updated.

From the repository root with the Android SDK configured, run these commands. The source package excludes prebuilt jars, so use the installed Gradle command or generate your own Gradle wrapper.

```sh
cd product/mobile/android
gradle assembleDebug
adb install -r build/outputs/apk/debug/HyperAgent-debug.apk
```

For Android Studio, run `gradle wrapper --gradle-version 8.11.1` inside the Android folder once, then open the folder and select **Run** with your emulator or device. Use the debug build only for development. For private distribution create a signed release using a keystore you control and keep outside the repo.

## iPhone or iPad

On a Mac, install Xcode with the iOS SDK and [XcodeGen](https://github.com/yonaskolb/XcodeGen). The deployment target is iOS 16.0. Start in the repository root.

```sh
brew install xcodegen
cd product/mobile/ios
swift Icon.swift
xcodegen generate
open HyperAgent.xcodeproj
```

Choose the HyperAgent scheme and a simulator, then press **Run**. For a physical phone, select the target, open **Signing & Capabilities**, pick your Apple development team and use a unique bundle ID. Save lasting bundle ID changes in `project.yml` before regenerating. Run on the connected device. Apple's signing and distribution controls apply. No signing identities or store submissions are included.

To compile a simulator build from the generated project, run the following in the same folder.

```sh
xcodebuild -project HyperAgent.xcodeproj -scheme HyperAgent \
  -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build
```

## Verify before using real data

From this folder run `java tests/HostCheck.java` with JDK 17 or later for the host validation tests and Java syntax check. That test works without Android libraries. Build both targets and run the following checks on a test workspace before distributing.

| Check | Expected behaviour |
|---|---|
| Enter an HTTP address or a URL with sign-in details, path or token | Connection screen rejects it. |
| Connect through a trusted HTTPS address, then sign in | Workspace opens. A new session may be required after restarting. |
| Open an employer's HTTPS job link | The phone asks before leaving the app. Check the destination before proceeding. |
| Import a small synthetic file | The operating system presents the file chooser. Cancel once and repeat to test recovery. |
| Export a sample workbook or document | Choose a destination and open the saved file. Check it has valid content. |
| Turn off the connection, then restore and reload | The app offers a way back to the host. |
| Sign out, forget the workspace and restart | Connection screen appears. |

Downloads require a same-origin GET returning an attachment. Android repeats that GET using the workspace cookie and disables redirects. iOS hands the original download to WebKit and clears its temporary export after the save dialog. Keep exports under 20 MB. If a download fails on Android the system picker may leave an empty file. Avoid storing private exports in shared folders.
