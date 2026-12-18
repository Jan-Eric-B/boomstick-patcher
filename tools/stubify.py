"""The offline service stubs of profile v4.2, written at build time from the player's own decode: whole smali
methods of the original decode replaced with stub bodies (aodd_gen.Method: the exact .method line must occur
once, the method runs to its .end method). Reads the decode, writes the complete stubbed files to OUT_DIR (never
edits its input); the build copies them over the decode. Output has LF line ends. Nothing of the original
classes is stored in the patcher: only the method headers (anchors) and our stub bodies.

Usage: stubify.py APKTOOL_DECODE_DIR OUT_DIR
  APKTOOL_DECODE_DIR  `java -jar apktool.jar d` of the original 1.1.1 APK (only smali/ is read)
  OUT_DIR             an empty work folder (writes smali/...)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import GenError, Method, edited_text, read, write

BF = 'Lcom/backflipstudios/'
PE = BF + 'bf_core/error/PlatformError;'
NH = BF + 'bf_core/jni/NativeHandle;'
GVA = BF + 'bf_google_video_ads/GoogleVideoAds;'
GVAR = BF + 'bf_google_video_ads/GoogleVideoAdsResponse;'

def noop(header, why):
    """A void method that does nothing, with the reason as a comment."""
    return Method(header, header + '\n    .locals 0\n\n    # aodd v4: %s\n    return-void\n.end method' % why)


STUBS = {}   # {path relative to the decode root: [Method, ...]}

# ---------------- Google video ads ("free coins" rewarded video)
f = 'smali/com/backflipstudios/bf_google_video_ads/GoogleVideoAds.smali'
STUBS[f] = [noop(
    '.method public declared-synchronized enable()V',
    'stub. The AdMob RewardedVideoAd is never created; preload/isAdReady/show\n'
    '    # answer through their posted runnables (GoogleVideoAds$1/$2/$3) with "not available".')]

f = 'smali/com/backflipstudios/bf_google_video_ads/GoogleVideoAds$2.smali'
STUBS[f] = [Method('.method public run()V', '''.method public run()V
    .locals 4

    # aodd v4: stub for the posted preload runnable. No ad request is made. Mirrors
    # GoogleVideoAdsListener.onRewardedVideoAdFailedToLoad: a cancelled preload is cleaned up,
    # otherwise native gets nativePreloadAdCallback(handle, AdNotAvailable) on the main thread.
    iget-object v1, p0, Lcom/backflipstudios/bf_google_video_ads/GoogleVideoAds$2;->this$0:%(GVA)s

    monitor-enter v1

    :try_start_0
    invoke-static {v1}, %(GVA)s->access$900(%(GVA)s)Z

    move-result v0

    if-eqz v0, :cond_0

    invoke-virtual {v1}, %(GVA)s->handleCancelledPreloadCallback()V

    monitor-exit v1

    return-void

    :cond_0
    const/4 v0, 0x0

    invoke-static {v1, v0}, %(GVA)s->access$302(%(GVA)sLjava/lang/String;)Ljava/lang/String;

    monitor-exit v1
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0

    invoke-static {v1}, %(GVA)s->access$100(%(GVA)s)%(NH)s

    move-result-object v0

    invoke-virtual {v0}, %(NH)s->swap()%(NH)s

    move-result-object v0

    invoke-virtual {v0}, %(NH)s->get()J

    move-result-wide v0

    const/4 v2, 0x2

    const-string v3, "aodd v4: offline build, video ads disabled"

    invoke-static {v2, v3}, %(GVAR)s->createPlatformError(ILjava/lang/String;)%(PE)s

    move-result-object v2

    invoke-static {v0, v1, v2}, %(GVA)s->access$700(J%(PE)s)V

    return-void

    :catchall_0
    move-exception v0

    :try_start_1
    monitor-exit v1
    :try_end_1
    .catchall {:try_start_1 .. :try_end_1} :catchall_0

    throw v0
.end method''' % dict(GVA=GVA, NH=NH, PE=PE, GVAR=GVAR))]

f = 'smali/com/backflipstudios/bf_google_video_ads/GoogleVideoAds$1.smali'
STUBS[f] = [Method('.method public run()V', '''.method public run()V
    .locals 6

    # aodd v4: stub for the posted show runnable. Same as the original "RewardedVideoAd is not
    # ready" branch: nativeShowVideoCallback(handle, 0, null, AdNotAvailable), so no reward is granted.
    iget-object v0, p0, Lcom/backflipstudios/bf_google_video_ads/GoogleVideoAds$1;->this$0:%(GVA)s

    invoke-static {v0}, %(GVA)s->access$100(%(GVA)s)%(NH)s

    move-result-object v0

    invoke-virtual {v0}, %(NH)s->swap()%(NH)s

    move-result-object v0

    invoke-virtual {v0}, %(NH)s->get()J

    move-result-wide v0

    const/4 v2, 0x0

    const/4 v3, 0x0

    const/4 v4, 0x2

    const-string v5, "aodd v4: offline build, video ads disabled"

    invoke-static {v4, v5}, %(GVAR)s->createPlatformError(ILjava/lang/String;)%(PE)s

    move-result-object v4

    invoke-static {v0, v1, v2, v3, v4}, %(GVA)s->access$200(JFLjava/lang/String;%(PE)s)V

    return-void
.end method''' % dict(GVA=GVA, NH=NH, PE=PE, GVAR=GVAR))]

f = 'smali/com/backflipstudios/bf_google_video_ads/GoogleVideoAds$3.smali'
STUBS[f] = [Method('.method public run()V', '''.method public run()V
    .locals 4

    # aodd v4: stub for the posted isAdReady runnable: always nativeIsAdReadyCallback(handle, false, null).
    iget-wide v0, p0, Lcom/backflipstudios/bf_google_video_ads/GoogleVideoAds$3;->val$handle:J

    const/4 v2, 0x0

    const/4 v3, 0x0

    invoke-static {v0, v1, v2, v3}, %(GVA)s->access$800(JZ%(PE)s)V

    return-void
.end method''' % dict(GVA=GVA, PE=PE))]

# ---------------- Interstitial ads (DFP)
f = 'smali/com/backflipstudios/bf_ads/google_mobile_ads/InterstitialAd.smali'
IA = BF + 'bf_ads/google_mobile_ads/InterstitialAd;'
STUBS[f] = [Method('.method public createInterstitial([Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;Z)V', '''.method public createInterstitial([Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;Z)V
    .locals 2

    # aodd v4: stub. No PublisherInterstitialAd is created, so the posted runnable
    # (InterstitialAd$1) finds none and sends nativeInterstitialSingal(ERROR, "Interstitial not valid")
    # on the main thread, the SDK's normal failure route. isInterstitialValid() stays false and
    # showInterstitial() answers ERROR as well.
    invoke-direct {p0}, %(IA)s->releaseInterstitial()V

    invoke-static {}, Lcom/backflipstudios/bf_core/application/ApplicationContext;->getMainHandlerInstance()Landroid/os/Handler;

    move-result-object v0

    new-instance v1, Lcom/backflipstudios/bf_ads/google_mobile_ads/InterstitialAd$1;

    invoke-direct {v1, p0, p1, p2, p4}, Lcom/backflipstudios/bf_ads/google_mobile_ads/InterstitialAd$1;-><init>(%(IA)s[Ljava/lang/String;[Ljava/lang/String;Z)V

    invoke-virtual {v0, v1}, Landroid/os/Handler;->post(Ljava/lang/Runnable;)Z

    return-void
.end method''' % dict(IA=IA))]

# ---------------- In-app purchases (Google Play billing v3)
f = 'smali/com/backflipstudios/bf_iap/google/IAP.smali'
IAP = BF + 'bf_iap/google/IAP;'
STUBS[f] = [Method('.method public init(J)V', '''.method public init(J)V
    .locals 2

    # aodd v4: stub. Never binds to Google Play billing. Takes the original "no billing service"
    # branch: nativeBillingServiceAvailable(BILLING_UNAVAILABLE) inline, as native expects for init.
    # m_billingService stays null, so canPurchase() is false and getProducts, getPurchases,
    # purchaseProduct and consumePurchase fail fast through their own null checks.
    const/4 v0, 0x3

    const-string v1, "aodd v4: offline build, Google Play billing disabled"

    invoke-direct {p0, v0, v1}, %(IAP)s->createPlatformError(ILjava/lang/String;)%(PE)s

    move-result-object v0

    invoke-static {v0, p1, p2}, %(IAP)s->nativeBillingServiceAvailable(%(PE)sJ)V

    return-void
.end method''' % dict(IAP=IAP, PE=PE))]

# ---------------- HTTP (only user: the Overmind backend, https://iris-prod.beast-dev.com)
f = 'smali/com/backflipstudios/bf_http/HttpConnection.smali'
STUBS[f] = [Method('.method public execute(Ljava/lang/String;Ljava/lang/String;III)Lcom/backflipstudios/bf_core/error/PlatformError;',
'''.method public execute(Ljava/lang/String;Ljava/lang/String;III)%(PE)s
    .locals 2

    # aodd v4: stub. No request is sent (the Backflip/Overmind backend is gone). Returns what the
    # original returns with no connection: PlatformError(errorDomain, message, noConnectionCode).
    # Native reads only getMessage/getCode on an error, never the (null) response.
    new-instance v0, %(PE)s

    const-string v1, "aodd v4: offline build, network disabled"

    invoke-direct {v0, p2, v1, p3}, %(PE)s-><init>(Ljava/lang/String;Ljava/lang/String;I)V

    return-object v0
.end method''' % dict(PE=PE))]

# ---------------- Analytics
f = 'smali/com/backflipstudios/bf_flurry/FlurryAnalytics.smali'
STUBS[f] = [noop(
    '.method public declared-synchronized startSession()V',
    'stub. Flurry is never initialised; m_sessionStarted stays false, so logEvent,\n'
    '    # logError, stopSession and onActivityPause do nothing.')]

f = 'smali/com/backflipstudios/bf_localytics/BFLocalytics.smali'
STUBS[f] = [noop(h, 'stub. Localytics is never integrated; analytics calls are dropped\n'
                     '    # (onActivityPause/Resume are already guarded by m_sessionStarted, which stays false).')
            for h in ['.method public declared-synchronized startSession()V',
                      '.method public declared-synchronized associateUserId(Ljava/lang/String;)V',
                      '.method public declared-synchronized associateUserInformation([Ljava/lang/String;[Ljava/lang/String;)V',
                      '.method public declared-synchronized disassociateUserInformation([Ljava/lang/String;)V',
                      '.method public declared-synchronized setCustomDimensions([Ljava/lang/String;)V',
                      '.method public declared-synchronized tagEvent(Ljava/lang/String;[Ljava/lang/String;[Ljava/lang/String;J)V',
                      '.method public declared-synchronized tagScreen(Ljava/lang/String;)V']]

# ---------------- Crash reporting (HockeyApp + Breakpad)
f = 'smali/com/backflipstudios/bf_hockeyapp/HockeyApp.smali'
STUBS[f] = [
    noop('.method public onActivityCreate()V',
         'stub. Breakpad is not installed (nativeInstallBreakpad skipped): its signal handlers\n'
         '    # and ptrace code are a risk under a translator, and the HockeyApp server is gone.'),
    noop('.method public onActivityResume(Z)V',
         'stub. No CrashManager.register / NativeCrashManager.handleDumpFiles (dead endpoint).')]

# ---------------- Install tracking / ad mediation
f = 'smali/com/backflipstudios/bf_google_conversion_tracking/ConversionTracking.smali'
STUBS[f] = [noop(
    '.method static TrackConversion(Ljava/lang/String;)V',
    'stub. No DoubleClick conversion ping.')]

f = 'smali/com/backflipstudios/bf_applovin/AppLovin.smali'
STUBS[f] = [Method('.method public static registerAdMediationAdaptors()V', '''.method public static registerAdMediationAdaptors()V
    .locals 0

    # aodd v4: stub. AppLovinSdk is never initialised and no mediation adapter is registered.
    return-void
.end method''')]

# ---------------- Push (GCM)
f = 'smali/com/backflipstudios/bf_notification_google/PushNotifications.smali'
STUBS[f] = [Method('.method public static areRemoteNotificationsAvailable()Z', '''.method public static areRemoteNotificationsAvailable()Z
    .locals 1

    # aodd v4: stub. Remote (GCM) notifications are unavailable; no Play Services check.
    const/4 v0, 0x0

    return v0
.end method''')]

f = 'smali/com/backflipstudios/bf_notification_google/PushNotificationRegistrationIntentService.smali'
STUBS[f] = [Method('.method static acquireInstanceIDToken()Ljava/lang/String;', '''.method static acquireInstanceIDToken()Ljava/lang/String;
    .locals 1

    # aodd v4: stub. No GCM InstanceID token request. A null token makes
    # registerForRemoteNotifications take its existing error path (nativeOnPushTokenReceived with
    # an error, from its AsyncTask) and makes the service and launch thread do nothing.
    const/4 v0, 0x0

    return-object v0
.end method''')]

# ---------------- Advertising id
f = 'smali/com/backflipstudios/bf_core/information/Information.smali'
STUBS[f] = [Method('.method public getAdvertisingInfo(J)V', '''.method public getAdvertisingInfo(J)V
    .locals 4

    # aodd v4: stub. No Play Services advertising-id lookup. Same inline answer as the original
    # "Play Services not available" branch (the one Armbat already takes today).
    const-string v0, ""

    const/4 v1, 0x0

    const/4 v2, 0x1

    const-string v3, "aodd v4: offline build, advertising id disabled"

    invoke-static {v2, v3}, Lcom/backflipstudios/bf_core/information/InformationResponse;->createError(ILjava/lang/String;)%(PE)s

    move-result-object v2

    invoke-static {v0, v1, v2, p1, p2}, Lcom/backflipstudios/bf_core/information/Information;->nativeAdvertisingInfoCallback(Ljava/lang/String;Z%(PE)sJ)V

    return-void
.end method''' % dict(PE=PE))]


def main(argv):
    if len(argv) != 3:
        sys.exit(__doc__)
    dec, out = argv[1:3]
    if os.path.realpath(dec) == os.path.realpath(out):
        sys.exit('OUT_DIR must not be the decode: stubify.py writes new files and never edits its input')
    try:
        for rel, edits in STUBS.items():
            text = edited_text(read(os.path.join(dec, rel)), edits, rel, keep_crlf=False)
            write(os.path.join(out, rel), text)
            print('stubbed', rel, ', '.join(e.header.split(' ')[-1] for e in edits))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
