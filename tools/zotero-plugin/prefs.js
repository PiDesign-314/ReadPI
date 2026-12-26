// BabelDOC Studio <-> Zotero bridge — default preferences.
//
// Zotero 7 reads this file from the add-on root on install/enable and on every
// start (the old defaults/preferences/ directory is not used by bootstrapped
// add-ons).  The pane in prefs.xhtml writes user values on top of these.
pref("extensions.babeldoc.launchInfoPath", "");
pref("extensions.babeldoc.appPath", "");
// 远程服务器地址，例如 https://example.org/readpi/app。留空 = 只找本机 127.0.0.1。
pref("extensions.babeldoc.host", "");
// 公网共享版在 ReadPI 首页生成的访客工作区连接码。只以请求头发送。
pref("extensions.babeldoc.token", "");
// The port stays a *string* on purpose: Zotero's preference-pane binding writes
// form values as strings, and an int pref would reject it.  "" / "0" = auto.
pref("extensions.babeldoc.port", "");
pref("extensions.babeldoc.autoLaunch", true);
pref("extensions.babeldoc.passPage", true);
// Translation write-back is opt-out: finished PDFs become child attachments
// of their Zotero parent and are uploaded by Zotero's own cloud sync.
pref("extensions.babeldoc.syncTranslations", true);
pref("extensions.babeldoc.syncDual", true);
