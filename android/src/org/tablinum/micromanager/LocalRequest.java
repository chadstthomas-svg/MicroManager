package org.tablinum.micromanager;

import android.content.ContentResolver;
import android.net.Uri;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/** Experimental local handoff. The host retains the selected URI grant and controls all transport. */
public final class LocalRequest implements AutoCloseable {
    private final String fileHash;
    private final String queryHash;
    private String query;

    private static MessageDigest hash() {
        try { return MessageDigest.getInstance("SHA-256"); }
        catch (NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }

    private static String hex(byte[] bytes) {
        StringBuilder b = new StringBuilder();
        for (byte v : bytes) {
            b.append(Character.forDigit((v >> 4) & 15, 16));
            b.append(Character.forDigit(v & 15, 16));
        }
        return b.toString();
    }

    private static String fingerprint(ContentResolver resolver, Uri source) throws IOException {
        if (!"content".equals(source.getScheme())) throw new IOException("Select a document URI");
        MessageDigest digest = hash();
        try (InputStream in = resolver.openInputStream(source)) {
            if (in == null) throw new IOException("File unavailable");
            int size = 0;
            byte[] block = new byte[65536];
            for (int n; (n = in.read(block)) >= 0;) {
                if (n == 0 || (size += n) > 33554432) throw new IOException("Read limit");
                digest.update(block, 0, n);
            }
            if (size == 0) throw new IOException("Empty file");
        }
        return hex(digest.digest());
    }

    /** Run on a background thread after the user selects a document. */
    public LocalRequest(ContentResolver resolver, Uri source, String term) throws IOException {
        query = term.trim();
        if (query.isEmpty() || query.length() > 512) throw new IOException("Invalid query");
        fileHash = fingerprint(resolver, source);
        queryHash = hex(hash().digest(query.getBytes(StandardCharsets.UTF_8)));
    }

    public synchronized JSONObject request() throws JSONException {
        if (query == null) throw new IllegalStateException("Closed");
        return new JSONObject().put("task",query).put("sha256",fileHash)
                .put("task_sha256",queryHash).put("output","evidence")
                .put("destinations",new JSONArray().put("local"));
    }

    /** Version binding only. The host must authenticate replies and render excerpts as data. */
    public synchronized boolean matches(ContentResolver resolver, Uri source, JSONObject reply)
            throws IOException {
        return query != null && fileHash.equals(reply.optString("sha256"))
                && queryHash.equals(reply.optString("task_sha256"))
                && "review".equals(reply.optString("status")) && reply.optJSONArray("evidence") != null
                && fileHash.equals(fingerprint(resolver, source));
    }

    @Override public synchronized void close() { query = null; }
}
