#!/usr/bin/env python3
"""v0.12.3 HybridBridge.java patch (exact-string, asserted)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "app", "src", "main", "java", "com", "samo", "quizlite",
                 "HybridBridge.java")


def main():
    s = open(P, encoding="utf-8").read()

    def rep(a, b, label, count=1):
        nonlocal s
        n = s.count(a)
        if n < count:
            raise SystemExit("PATCH_MISSING %s (found %d)" % (label, n))
        s = s.replace(a, b, count)

    # ------------------------------------------------ 1. imports / constants
    rep("import android.content.Context;", "import android.content.Context;\nimport android.content.SharedPreferences;",
        "SharedPreferences import")

    rep("""    private static final String TAG = "QuizLite.WebUI";""",
        """    private static final String TAG = "QuizLite.WebUI";
    /** Separate file so a corrupt/legacy value can never poison QuizPrefs. */
    private static final String CONN_FILE = "quiz_lite_conn";""", "conn file const")

    # ------------------------------------------------ 2. conn helpers
    rep("""    private static String labelForMode(String mode) {""",
        """    private SharedPreferences connPrefs() {
        return app.getSharedPreferences(CONN_FILE, Context.MODE_PRIVATE);
    }

    /** Any edit to these fields invalidates a previous "verified" result. */
    private static String connKey(LlmProfile a) {
        return a.id + "|" + a.baseUrl + "|" + a.model + "|" + a.apiKey + "|" +
                (a.fullEndpoint ? "1" : "0");
    }

    private void markConn(boolean ok, LlmProfile a) {
        try {
            connPrefs().edit()
                    .putBoolean("ok", ok)
                    .putString("key", ok ? connKey(a) : "")
                    .commit();
        } catch (Throwable t) {
            Log.w(TAG, "markConn failed", t);
        }
    }

    private boolean connVerified(LlmProfile a) {
        try {
            SharedPreferences sp = connPrefs();
            return sp.getBoolean("ok", false) && connKey(a).equals(sp.getString("key", ""));
        } catch (Throwable t) {
            return false;
        }
    }

    private static boolean configComplete(LlmProfile a) {
        return a != null && a.baseUrl != null && !a.baseUrl.trim().isEmpty()
                && a.model != null && !a.model.trim().isEmpty();
    }

    private static String labelForMode(String mode) {""", "conn helpers")

    # ------------------------------------------------ 3. state() fields
    rep("""            put(o, "version", "0.12.0");""",
        """            put(o, "version", "0.12.3");
            put(o, "configComplete", configComplete(a));
            put(o, "connOk", connVerified(a));
            put(o, "connTested", connPrefs().getBoolean("tested", false));""", "state version+conn")

    rep("""            put(o, "accentLabel", labelForMode(p.getThemeMode()));""",
        """            // The "配色" chips live under the TRIGGER BUTTON group, so their
            // labels come from TriggerStyle, not ThemeColors. Previously the
            // chip labels were a different set entirely and never highlighted.
            put(o, "accentLabel", TriggerStyle.COLOR_LABELS[
                    TriggerStyle.indexOfColor(p.getTriggerColorMode())]);""", "accentLabel")

    # ------------------------------------------------ 4. accent writes BOTH
    rep("""            case "accent": {
                String label = str(p, "value", "");
                for (int i = 0; i < ThemeColors.MODES.length; i++) {
                    if (ThemeColors.LABELS[i].equals(label)) {
                        prefs.setThemeMode(ThemeColors.MODES[i]);
                        return result(true, "");
                    }
                }
                return result(false, "该配色暂未在本机启用");
            }""",
        """            case "accent": {
                String label = str(p, "value", "");
                // One chip drives BOTH the app accent ramp and the floating
                // trigger colour. Writing only theme_mode was the reason the
                // real bubble never changed colour.
                for (int i = 0; i < TriggerStyle.COLOR_LABELS.length; i++) {
                    if (TriggerStyle.COLOR_LABELS[i].equals(label)) {
                        prefs.setTriggerColorMode(TriggerStyle.COLOR_MODES[i]);
                        if (i < ThemeColors.MODES.length) {
                            prefs.setThemeMode(ThemeColors.MODES[i]);
                        }
                        return result(true, "");
                    }
                }
                return result(false, "该配色暂未在本机启用");
            }""", "accent dual write")

    # ------------------------------------------------ 5. alpha writes BOTH
    rep("""            case "alpha": {
                prefs.setOverlayAlpha(integer(p, "value", prefs.getOverlayAlpha()));
                return result(true, "");
            }""",
        """            case "alpha": {
                int v = integer(p, "value", prefs.getOverlayAlpha());
                prefs.setOverlayAlpha(v);
                // The trigger bubble reads triggerAlpha, the answer card reads
                // overlayAlpha. Keep them in sync so the preview matches both.
                prefs.setTriggerAlpha(v);
                return result(true, "");
            }""", "alpha dual write")

    # ------------------------------------------------ 6. explicit apply action
    rep("""            case "appearance": {
                ThemeAppearance.setMode(app, str(p, "mode", ThemeAppearance.SYSTEM));
                return result(true, "");
            }""",
        """            case "appearance": {
                ThemeAppearance.setMode(app, str(p, "mode", ThemeAppearance.SYSTEM));
                return result(true, "");
            }
            case "apply_appearance": {
                // Rebuild the long-lived SYSTEM_ALERT_WINDOW so an already
                // visible bubble/card picks up the new size, shape, colour and
                // opacity immediately instead of only on the next trigger.
                QuizController.rebuildOverlay(app);
                QuizController.onSettingsChanged(app);
                return result(true, "已重建悬浮窗");
            }""", "apply_appearance")

    # ------------------------------------------------ 7. side effects
    rep("""                case "toggle": case "alpha": case "setting": case "accent":
                case "config_save": case "config_active": case "config_delete":
                case "config_new": case "kb_toggle": case "rule_add":
                case "rule_delete": case "rule_toggle":
                    QuizController.onSettingsChanged(app);
                    break;""",
        """                case "alpha": case "setting": case "accent":
                    // These change the bubble's geometry/colour: rebuilding is
                    // stronger than onSettingsChanged (which only re-applies
                    // the trigger button on the existing window).
                    QuizController.rebuildOverlay(app);
                    QuizController.onSettingsChanged(app);
                    break;
                case "toggle":
                case "config_save": case "config_active": case "config_delete":
                case "config_new": case "kb_toggle": case "rule_add":
                case "rule_delete": case "rule_toggle":
                    QuizController.onSettingsChanged(app);
                    break;""", "side effects")

    # ------------------------------------------------ 8. invalidate conn on profile edits
    rep("""            case "config_active": {
                prefs.setActiveProfileId(str(p, "id", ""));
                return result(true, "");
            }""",
        """            case "config_active": {
                prefs.setActiveProfileId(str(p, "id", ""));
                connPrefs().edit().putBoolean("tested", true).commit();
                return result(true, "");
            }""", "config_active tested")

    rep("""            case "config_save": {""",
        """            case "config_save": {
                markConn(false, new QuizPrefs(app).activeProfile());""", "config_save invalidate")

    # ------------------------------------------------ 9. testConnection persists
    rep("""            int code = conn.getResponseCode();
            if (code < 200 || code >= 300) {
                return result(false, "HTTP " + code + "，可手动填写模型名");
            }""",
        """            int code = conn.getResponseCode();
            if (code < 200 || code >= 300) {
                markConn(false, a);
                connPrefs().edit().putBoolean("tested", true).commit();
                return result(false, "HTTP " + code + "，可手动填写模型名");
            }""", "test fail persist")

    rep("""            String body = readAll(conn.getInputStream());
            JSONObject o = result(true, "网关可达");""",
        """            String body = readAll(conn.getInputStream());
            markConn(true, a);
            connPrefs().edit().putBoolean("tested", true).commit();
            JSONObject o = result(true, "网关可达");""", "test ok persist")

    rep("""        } catch (Throwable t) {
            return result(false, "连接失败：" + (t.getMessage() == null
                    ? t.getClass().getSimpleName() : t.getMessage()));
        } finally {
            if (conn != null) conn.disconnect();
        }
    }""",
        """        } catch (Throwable t) {
            LlmProfile a2 = new QuizPrefs(app).activeProfile();
            markConn(false, a2);
            connPrefs().edit().putBoolean("tested", true).commit();
            return result(false, "连接失败：" + (t.getMessage() == null
                    ? t.getClass().getSimpleName() : t.getMessage()));
        } finally {
            if (conn != null) conn.disconnect();
        }
    }""", "test exception persist")

    # ------------------------------------------------ 10. plugin result detail
    rep("""            case "plugin_install": case "plugin_update": {
                try {
                    EnhancedParser.InstallResult r = EnhancedParser.install(app);
                    return result(r.ok, r.ok ? "已安装增强解析插件" : r.message);
                } catch (Throwable t) {
                    return result(false, "安装失败：" + t.getMessage());
                }
            }""",
        """            case "plugin_install": case "plugin_update": {
                try {
                    Log.i(TAG, "plugin install start (download + sha256 verify)");
                    EnhancedParser.InstallResult r = EnhancedParser.install(app);
                    return result(r.ok, r.ok
                            ? ("已安装并校验 v" + EnhancedParser.installedVersion(app))
                            : r.message);
                } catch (Throwable t) {
                    return result(false, "安装失败：" +
                            (t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage()));
                }
            }""", "plugin result")

    open(P, "w", encoding="utf-8").write(s)
    print("PATCH_HYBRIDBRIDGE_OK bytes=%d" % len(s.encode()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
