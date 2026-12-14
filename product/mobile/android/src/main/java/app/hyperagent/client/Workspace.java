package app.hyperagent.client;

import java.net.URI;
import java.util.Locale;

/** Only an HTTPS origin, never a path, access token or sign-in URL. */
final class Workspace {
    static String httpsOrigin(String value) {
        if (value == null || !value.startsWith("https://")) return null;
        try {
            URI u = URI.create(value).parseServerAuthority();
            String h = u.getHost();
            int p = u.getPort();
            if (h == null || u.getRawUserInfo() != null || u.getRawAuthority().endsWith(":")
                    || p == 0 || p > 65535 || !h.matches("[a-zA-Z0-9.-]+")) return null;
            return "https://" + h.toLowerCase(Locale.ROOT) + (p == 443 || p == -1 ? "" : ":" + p);
        } catch (Exception invalid) {
            return null;
        }
    }

    static String configure(String value) {
        if (value == null) return null;
        String s = value.trim();
        String origin = httpsOrigin(s);
        if (origin == null) return null;
        URI u = URI.create(s);
        String path = u.getRawPath();
        return u.getRawQuery() == null && u.getRawFragment() == null
                && (path.isEmpty() || path.equals("/")) ? origin : null;
    }
}
