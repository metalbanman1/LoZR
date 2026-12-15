package io.github.ladxr.android;

import android.content.ContentResolver;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;

import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * A music pack (an MSU-1 pack made for A Link to the Past: "name.msu" and "name-N.pcm" files) copied from a zip or a
 * folder into the "LoZR music" folder of the ROM folder, where the LoZR RetroArch core looks for it first.
 */
class MusicPack {
    static final String FOLDER = "LoZR music";

    interface Progress {
        /** Files copied so far, bytes copied so far. Returns false to stop. */
        boolean update(int files, long bytes);
    }

    /** What was copied: the pack's name (its .msu file's) and its number of tracks. */
    static class Result {
        String name = null;
        int tracks = 0;
    }

    private static boolean wanted(String path) {
        String name = baseName(path);
        String lower = name.toLowerCase(Locale.ROOT);
        return !name.startsWith(".") && !path.contains("__MACOSX") && (lower.endsWith(".pcm") || lower.endsWith(".msu"));
    }

    private static String baseName(String path) {
        int slash = Math.max(path.lastIndexOf('/'), path.lastIndexOf('\\'));
        return slash >= 0 ? path.substring(slash + 1) : path;
    }

    /** Document id of the child named name of parentId in the tree, or null. */
    private static String findChild(ContentResolver resolver, Uri tree, String parentId, String name) {
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentId);
        try (Cursor c = resolver.query(children, new String[]{Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME},
                null, null, null)) {
            while (c != null && c.moveToNext()) {
                if (name.equals(c.getString(1))) return c.getString(0);
            }
        }
        return null;
    }

    /** The ROM folder's "LoZR music" folder, emptied (or made): its document Uri. */
    static Uri freshFolder(ContentResolver resolver, Uri romFolder) throws IOException {
        String rootId = DocumentsContract.getTreeDocumentId(romFolder);
        String old = findChild(resolver, romFolder, rootId, FOLDER);
        if (old != null) DocumentsContract.deleteDocument(resolver, DocumentsContract.buildDocumentUriUsingTree(romFolder, old));
        Uri parent = DocumentsContract.buildDocumentUriUsingTree(romFolder, rootId);
        Uri folder = DocumentsContract.createDocument(resolver, parent, Document.MIME_TYPE_DIR, FOLDER);
        if (folder == null) throw new IOException("could not make the folder " + FOLDER);
        return folder;
    }

    /** Whether the ROM folder has a "LoZR music" folder. */
    static boolean exists(ContentResolver resolver, Uri romFolder) {
        return findChild(resolver, romFolder, DocumentsContract.getTreeDocumentId(romFolder), FOLDER) != null;
    }

    /** The ROM folder's "LoZR music" folder removed (if there). */
    static void remove(ContentResolver resolver, Uri romFolder) throws IOException {
        String rootId = DocumentsContract.getTreeDocumentId(romFolder);
        String old = findChild(resolver, romFolder, rootId, FOLDER);
        if (old != null) DocumentsContract.deleteDocument(resolver, DocumentsContract.buildDocumentUriUsingTree(romFolder, old));
    }

    private static long copy(InputStream in, ContentResolver resolver, Uri folder, String name, Result result,
                             int files, long bytes, Progress progress) throws IOException {
        Uri file = DocumentsContract.createDocument(resolver, folder, "application/octet-stream", name);
        if (file == null) throw new IOException("could not make " + name);
        byte[] buffer = new byte[256 * 1024];
        try (OutputStream out = resolver.openOutputStream(file, "w")) {
            if (out == null) throw new IOException("could not write " + name);
            int n;
            while ((n = in.read(buffer)) > 0) {
                out.write(buffer, 0, n);
                bytes += n;
                if (!progress.update(files, bytes)) throw new IOException("stopped");
            }
        }
        if (name.toLowerCase(Locale.ROOT).endsWith(".msu")) {
            if (result.name == null || name.compareTo(result.name) < 0) result.name = name.substring(0, name.length() - 4);
        } else {
            result.tracks++;
        }
        return bytes;
    }

    /** Copies a zip's pack files (at any depth, flattened) into folder. */
    static Result fromZip(ContentResolver resolver, Uri zip, Uri folder, Progress progress) throws IOException {
        Result result = new Result();
        int files = 0;
        long bytes = 0;
        InputStream raw = resolver.openInputStream(zip);
        if (raw == null) throw new IOException("could not open the zip");
        try (ZipInputStream in = new ZipInputStream(new BufferedInputStream(raw, 256 * 1024))) {
            ZipEntry entry;
            while ((entry = in.getNextEntry()) != null) {
                if (entry.isDirectory() || !wanted(entry.getName())) continue;
                bytes = copy(in, resolver, folder, baseName(entry.getName()), result, files, bytes, progress);
                files++;
            }
        }
        return result;
    }

    /** Copies a folder's pack files (it and the folders in it) into folder. */
    static Result fromFolder(ContentResolver resolver, Uri tree, Uri folder, Progress progress) throws IOException {
        Result result = new Result();
        List<String[]> found = new ArrayList<>();  // document id, name
        collect(resolver, tree, DocumentsContract.getTreeDocumentId(tree), found, 0);
        int files = 0;
        long bytes = 0;
        for (String[] f : found) {
            try (InputStream in = resolver.openInputStream(DocumentsContract.buildDocumentUriUsingTree(tree, f[0]))) {
                if (in == null) throw new IOException("could not read " + f[1]);
                bytes = copy(in, resolver, folder, f[1], result, files, bytes, progress);
            }
            files++;
        }
        return result;
    }

    private static void collect(ContentResolver resolver, Uri tree, String parentId, List<String[]> found, int depth) {
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentId);
        try (Cursor c = resolver.query(children, new String[]{Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME,
                Document.COLUMN_MIME_TYPE}, null, null, null)) {
            while (c != null && c.moveToNext()) {
                String id = c.getString(0), name = c.getString(1), mime = c.getString(2);
                if (Document.MIME_TYPE_DIR.equals(mime)) {
                    if (depth < 2) collect(resolver, tree, id, found, depth + 1);
                } else if (wanted(name)) {
                    found.add(new String[]{id, name});
                }
            }
        }
    }
}
