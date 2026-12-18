package pt.construpilot.aurora;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Depois de reiniciar o telemóvel, volta a pôr o assistente à mão (só se o utilizador o tiver ligado). */
public class AuroraArranque extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(i.getAction())) return;
        if (c.getSharedPreferences("aurora", Context.MODE_PRIVATE).getBoolean("bolha", false)) {
            try { AuroraBolha.ligar(c); } catch (Exception ignored) { }
        }
    }
}
