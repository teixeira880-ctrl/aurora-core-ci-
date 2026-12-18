package pt.construpilot.aurora;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.Intent;
import android.graphics.Path;
import android.graphics.Rect;
import android.os.Bundle;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.List;

/** Serviço de acessibilidade da Aurora: lê o ecrã (texto dos elementos) e toca/escreve/desliza a pedido. */
public class AuroraAccessService extends AccessibilityService {
    static volatile AuroraAccessService inst;
    private final List<AccessibilityNodeInfo> nos = new ArrayList<>();

    @Override protected void onServiceConnected() { inst = this; }
    @Override public void onAccessibilityEvent(AccessibilityEvent e) { }
    @Override public void onInterrupt() { }
    @Override public boolean onUnbind(Intent i) { inst = null; return super.onUnbind(i); }

    private static String curto(CharSequence c) { String s = c.toString().trim(); return s.length() > 160 ? s.substring(0, 160) + "…" : s; }

    synchronized String ecra() {
        nos.clear();
        JSONObject o = new JSONObject();
        try {
            AccessibilityNodeInfo raiz = getRootInActiveWindow();
            JSONArray arr = new JSONArray();
            o.put("app", raiz != null && raiz.getPackageName() != null ? raiz.getPackageName().toString() : "");
            percorrer(raiz, arr, 0);
            o.put("elementos", arr);
        } catch (Exception e) { try { o.put("erro", e.toString()); } catch (Exception ignored) { } }
        return o.toString();
    }

    private void percorrer(AccessibilityNodeInfo n, JSONArray arr, int nivel) throws Exception {
        if (n == null || nivel > 45 || arr.length() >= 250) return;
        if (n.isVisibleToUser()) {
            CharSequence t = n.getText(), d = n.getContentDescription();
            boolean util = n.isClickable() || n.isEditable() || n.isScrollable() || n.isCheckable()
                    || (t != null && t.length() > 0) || (d != null && d.length() > 0);
            if (util) {
                JSONObject e = new JSONObject();
                e.put("id", nos.size()); nos.add(n);
                if (t != null && t.length() > 0) e.put("texto", curto(t));
                if (d != null && d.length() > 0) e.put("desc", curto(d));
                CharSequence cls = n.getClassName();
                if (cls != null) { String c = cls.toString(); e.put("tipo", c.substring(c.lastIndexOf('.') + 1)); }
                if (n.isClickable()) e.put("clicavel", true);
                if (n.isEditable()) e.put("editavel", true);
                if (n.isScrollable()) e.put("rolavel", true);
                if (n.isCheckable()) e.put("marcado", n.isChecked());
                String vid = n.getViewIdResourceName();
                if (vid != null) e.put("vid", vid.replaceAll(".*:id/", ""));
                Rect r = new Rect(); n.getBoundsInScreen(r); e.put("xy", r.centerX() + "," + r.centerY());
                arr.put(e);
            }
        }
        for (int i = 0; i < n.getChildCount(); i++) percorrer(n.getChild(i), arr, nivel + 1);
    }

    private AccessibilityNodeInfo no(JSONObject a) {
        int id = a.optInt("id", -1);
        return id >= 0 && id < nos.size() ? nos.get(id) : null;
    }

    private boolean toque(int x, int y) {
        Path p = new Path(); p.moveTo(x, y);
        return dispatchGesture(new GestureDescription.Builder().addStroke(new GestureDescription.StrokeDescription(p, 0, 60)).build(), null, null);
    }

    private boolean deslizar(int x1, int y1, int x2, int y2) {
        Path p = new Path(); p.moveTo(x1, y1); p.lineTo(x2, y2);
        return dispatchGesture(new GestureDescription.Builder().addStroke(new GestureDescription.StrokeDescription(p, 0, 350)).build(), null, null);
    }

    synchronized String agir(String json) {
        JSONObject r = new JSONObject();
        try {
            JSONObject a = new JSONObject(json);
            String acao = a.optString("acao");
            boolean ok;
            AccessibilityNodeInfo n = no(a);
            int w = getResources().getDisplayMetrics().widthPixels, h = getResources().getDisplayMetrics().heightPixels;
            switch (acao) {
                case "tocar": {
                    if (n == null) { ok = false; break; }
                    AccessibilityNodeInfo c = n;
                    while (c != null && !c.isClickable()) c = c.getParent();
                    ok = c != null && c.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                    if (!ok) { Rect b = new Rect(); n.getBoundsInScreen(b); ok = toque(b.centerX(), b.centerY()); }
                    break;
                }
                case "escrever": {
                    if (n == null) { ok = false; break; }
                    n.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
                    Bundle b = new Bundle();
                    b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, a.optString("texto"));
                    ok = n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b);
                    break;
                }
                case "rolar": {
                    boolean baixo = !"cima".equals(a.optString("direcao"));
                    if (n != null && n.isScrollable()) ok = n.performAction(baixo ? AccessibilityNodeInfo.ACTION_SCROLL_FORWARD : AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD);
                    else ok = baixo ? deslizar(w / 2, h * 3 / 4, w / 2, h / 4) : deslizar(w / 2, h / 4, w / 2, h * 3 / 4);
                    break;
                }
                case "toque_xy": ok = toque(a.optInt("x"), a.optInt("y")); break;
                case "voltar": ok = performGlobalAction(GLOBAL_ACTION_BACK); break;
                case "inicio": ok = performGlobalAction(GLOBAL_ACTION_HOME); break;
                case "recentes": ok = performGlobalAction(GLOBAL_ACTION_RECENTS); break;
                case "notificacoes": ok = performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS); break;
                default: ok = false; r.put("erro", "ação desconhecida: " + acao);
            }
            r.put("ok", ok);
        } catch (Exception e) { try { r.put("ok", false); r.put("erro", e.toString()); } catch (Exception ignored) { } }
        return r.toString();
    }
}
