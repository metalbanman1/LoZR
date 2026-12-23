package io.github.ladxr.android;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentResolver;
import android.content.SharedPreferences;
import android.provider.DocumentsContract;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.Base64;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.Toast;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * Hosts the LADXR web UI (www/) in a WebView. The page, the Python sources and the
 * Pyodide runtime are all bundled as assets and served from a fake https origin, so the
 * randomizer runs fully offline on the device.
 */
public class MainActivity extends Activity {
    static final String ASSET_HOST = "appassets.androidplatform.net";
    static final String START_URL = "https://" + ASSET_HOST + "/index.html";
    static final String ASSET_ROOT = "web";

    private static final int REQUEST_OPEN_FILE = 1;
    private static final int REQUEST_SAVE_FILE = 2;
    private static final int REQUEST_PICK_FOLDER = 3;
    private static final int REQUEST_PICK_FILE = 4;
    private static final int REQUEST_PICK_PACK_ZIP = 5;
    private static final int REQUEST_PICK_PACK_FOLDER = 6;
    private static final int MAX_PICKED_FILE_SIZE = 16 * 1024 * 1024;
    private static final String PREFS = "ladxr";
    private static final String PREF_SAVE_FOLDER = "saveFolder";
    private static final String PREF_SETTINGS = "settings";
    private static final String PREF_MUSIC_PACK = "musicPack";

    private static final Map<String, String> MIME_TYPES = new HashMap<>();
    static {
        MIME_TYPES.put("html", "text/html");
        MIME_TYPES.put("htm", "text/html");
        MIME_TYPES.put("js", "text/javascript");
        MIME_TYPES.put("mjs", "text/javascript");
        MIME_TYPES.put("css", "text/css");
        MIME_TYPES.put("json", "application/json");
        MIME_TYPES.put("wasm", "application/wasm");
        MIME_TYPES.put("png", "image/png");
        MIME_TYPES.put("ico", "image/x-icon");
        MIME_TYPES.put("txt", "text/plain");
        MIME_TYPES.put("zip", "application/zip");
        MIME_TYPES.put("whl", "application/zip");
        MIME_TYPES.put("gz", "application/octet-stream");
        MIME_TYPES.put("tar", "application/x-tar");
    }

    private WebView webView;
    private ValueCallback<Uri[]> pendingFileCallback;
    private byte[] pendingSaveData;
    private String pendingSaveName;
    private String pendingSaveMime;
    private String pendingPickInput;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        webView = new WebView(this);
        webView.setLayoutParams(new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(webView);
        applySystemBarInsets(webView);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        // Needed for <input type=file>: the system file picker returns content:// URIs.
        settings.setAllowContentAccess(true);
        settings.setMediaPlaybackRequiresUserGesture(false);

        webView.addJavascriptInterface(new Bridge(), "LADXRAndroid");
        webView.setWebViewClient(new AssetWebViewClient());
        webView.setWebChromeClient(new ChromeClient());

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState);
        } else {
            webView.loadUrl(START_URL);
        }
    }

    /** Android 15+ draws apps edge-to-edge; keep the page clear of the status/navigation bars. */
    private void applySystemBarInsets(View view) {
        view.setOnApplyWindowInsetsListener((v, insets) -> {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime());
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            } else {
                v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                        insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            }
            return insets;
        });
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        webView.saveState(outState);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.destroy();
        }
        super.onDestroy();
    }

    @Override
    @SuppressWarnings("deprecation")
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQUEST_OPEN_FILE) {
            if (pendingFileCallback != null) {
                Uri[] result = null;
                if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                    result = new Uri[]{data.getData()};
                }
                pendingFileCallback.onReceiveValue(result);
                pendingFileCallback = null;
            }
        } else if (requestCode == REQUEST_SAVE_FILE) {
            byte[] bytes = pendingSaveData;
            boolean pendingSaveWasRom = pendingSaveName != null && pendingSaveName.toLowerCase(Locale.ROOT).endsWith(".gbc");
            clearPendingSave();
            if (resultCode == RESULT_OK && data != null && data.getData() != null && bytes != null) {
                writeToUri(data.getData(), bytes, pendingSaveWasRom ? "" : "Saved");
                if (pendingSaveWasRom) {
                    final Uri saved = data.getData();
                    new android.os.Handler(getMainLooper()).postDelayed(() -> offerPlay(saved, "Saved"), 300);
                }
            }
        } else if (requestCode == REQUEST_PICK_FILE) {
            String inputId = pendingPickInput;
            pendingPickInput = null;
            if (resultCode == RESULT_OK && data != null && data.getData() != null && inputId != null) {
                deliverPickedFile(inputId, data.getData());
            }
        } else if (requestCode == REQUEST_PICK_PACK_ZIP || requestCode == REQUEST_PICK_PACK_FOLDER) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                installMusicPack(data.getData(), requestCode == REQUEST_PICK_PACK_FOLDER);
            }
        } else if (requestCode == REQUEST_PICK_FOLDER) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                Uri folder = data.getData();
                try {
                    getContentResolver().takePersistableUriPermission(folder,
                            Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                } catch (SecurityException e) {
                    Toast.makeText(this, "Could not keep access to that folder", Toast.LENGTH_LONG).show();
                }
                getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(PREF_SAVE_FOLDER, folder.toString()).apply();
                refreshSaveFolderBar();
                if (pendingSaveData != null) {
                    saveToFolder(folder, pendingSaveName, pendingSaveMime, pendingSaveData);
                    clearPendingSave();
                }
            } else if (pendingSaveData != null) {
                // No folder chosen: fall back to saving this one file
                askForFile();
            }
        }
    }

    private void clearPendingSave() {
        pendingSaveData = null;
        pendingSaveName = null;
        pendingSaveMime = null;
    }

    private void writeToUri(Uri uri, byte[] bytes, String doneMessage) {
        new Thread(() -> {
            String message;
            try (OutputStream out = getContentResolver().openOutputStream(uri, "wt")) {
                if (out == null) throw new IOException("Could not open output");
                out.write(bytes);
                message = doneMessage;
            } catch (IOException | SecurityException e) {
                message = "Saving failed: " + e.getMessage();
            }
            final String toast = message;
            if (!toast.isEmpty()) runOnUiThread(() -> Toast.makeText(this, toast, Toast.LENGTH_SHORT).show());
        }).start();
    }

    // --- File inputs: the app reads the picked file and hands the bytes to the page ---

    private void pickFileFor(String inputId) {
        pendingPickInput = inputId;
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        try {
            startActivityForResult(intent, REQUEST_PICK_FILE);
        } catch (ActivityNotFoundException e) {
            pendingPickInput = null;
            Toast.makeText(this, "No file picker available", Toast.LENGTH_LONG).show();
        }
    }

    private String displayName(Uri uri) {
        try (android.database.Cursor cursor = getContentResolver().query(uri,
                new String[]{android.provider.OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst() && !cursor.isNull(0)) return cursor.getString(0);
        } catch (RuntimeException ignored) {
        }
        String last = uri.getLastPathSegment();
        return last != null ? last : "file";
    }

    private void deliverPickedFile(String inputId, Uri uri) {
        new Thread(() -> {
            try (InputStream in = getContentResolver().openInputStream(uri)) {
                if (in == null) throw new IOException("could not open the file");
                java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
                byte[] buffer = new byte[64 * 1024];
                int n;
                while ((n = in.read(buffer)) > 0) {
                    bytes.write(buffer, 0, n);
                    if (bytes.size() > MAX_PICKED_FILE_SIZE) throw new IOException("file is too large");
                }
                String name = displayName(uri);
                String base64 = Base64.encodeToString(bytes.toByteArray(), Base64.NO_WRAP);
                String script = "window.ladxrReceiveFile && ladxrReceiveFile("
                        + org.json.JSONObject.quote(inputId) + ", " + org.json.JSONObject.quote(name) + ", \"" + base64 + "\")";
                runOnUiThread(() -> webView.evaluateJavascript(script, null));
            } catch (IOException | SecurityException e) {
                runOnUiThread(() -> Toast.makeText(this, "Could not read the file: " + e.getMessage(), Toast.LENGTH_LONG).show());
            }
        }).start();
    }

    // --- Save folder: picked once, every generated file is saved into it ---

    private Uri getSaveFolder() {
        String value = getSharedPreferences(PREFS, MODE_PRIVATE).getString(PREF_SAVE_FOLDER, null);
        if (value == null) return null;
        Uri folder = Uri.parse(value);
        for (android.content.UriPermission permission : getContentResolver().getPersistedUriPermissions()) {
            if (permission.getUri().equals(folder) && permission.isWritePermission()) return folder;
        }
        return null;  // access was revoked
    }

    /** Readable folder name, e.g. "RetroArch/roms" from "primary:RetroArch/roms". */
    private static String folderName(Uri folder) {
        String id = DocumentsContract.getTreeDocumentId(folder);
        int colon = id.indexOf(':');
        String path = colon >= 0 ? id.substring(colon + 1) : id;
        return path.isEmpty() ? "(storage root)" : path;
    }

    private void saveToFolder(Uri folder, String name, String mime, byte[] bytes) {
        new Thread(() -> {
            String message;
            try {
                ContentResolver resolver = getContentResolver();
                Uri parent = DocumentsContract.buildDocumentUriUsingTree(folder, DocumentsContract.getTreeDocumentId(folder));
                Uri file = DocumentsContract.createDocument(resolver, parent, mime, name);
                if (file == null) throw new IOException("could not create the file");
                try (OutputStream out = resolver.openOutputStream(file, "wt")) {
                    if (out == null) throw new IOException("could not open the file");
                    out.write(bytes);
                }
                message = "Saved " + name + " to " + folderName(folder);
                if (name.toLowerCase(Locale.ROOT).endsWith(".gbc")) {
                    final Uri saved = file;
                    final String text = message;
                    runOnUiThread(() -> offerPlay(saved, text));
                    return;
                }
            } catch (IOException | SecurityException | IllegalArgumentException e) {
                message = "Saving to the folder failed (" + e.getMessage() + "), choose it again";
                getSharedPreferences(PREFS, MODE_PRIVATE).edit().remove(PREF_SAVE_FOLDER).apply();
                runOnUiThread(this::refreshSaveFolderBar);
            }
            final String toast = message;
            runOnUiThread(() -> Toast.makeText(this, toast, Toast.LENGTH_LONG).show());
        }).start();
    }

    private void pickSaveFolder() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        intent.addFlags(Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION
                | Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        try {
            startActivityForResult(intent, REQUEST_PICK_FOLDER);
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "No app available to pick a folder", Toast.LENGTH_LONG).show();
            if (pendingSaveData != null) askForFile();
        }
    }

    /** Save dialog for a single file (the original behaviour). */
    private void askForFile() {
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType(pendingSaveMime);
        intent.putExtra(Intent.EXTRA_TITLE, pendingSaveName);
        try {
            startActivityForResult(intent, REQUEST_SAVE_FILE);
        } catch (ActivityNotFoundException e) {
            clearPendingSave();
            Toast.makeText(this, "No app available to save files", Toast.LENGTH_LONG).show();
        }
    }

    // --- Music pack: copied once into the ROM folder's "LoZR music" folder (MusicPack), played by the LoZR core ---

    private void chooseMusicPack() {
        if (getSaveFolder() == null) {
            Toast.makeText(this, "Choose a ROM folder first (at the top of the page)", Toast.LENGTH_LONG).show();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("Add a music pack")
                .setMessage("Pick the pack's zip file, or its folder (with the .msu and .pcm files). It is copied into "
                        + folderName(getSaveFolder()) + "/" + MusicPack.FOLDER + ", next to your ROMs.\n\n"
                        + "Then make ROMs with Music: Music pack.")
                .setPositiveButton("Zip file", (d, w) -> {
                    Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                    startPicker(intent, REQUEST_PICK_PACK_ZIP);
                })
                .setNeutralButton("Folder", (d, w) -> startPicker(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE),
                        REQUEST_PICK_PACK_FOLDER))
                .setNegativeButton("Cancel", null)
                .show();
    }

    private void startPicker(Intent intent, int request) {
        try {
            startActivityForResult(intent, request);
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "No file picker available", Toast.LENGTH_LONG).show();
        }
    }

    private void installMusicPack(Uri source, boolean isFolder) {
        Uri romFolder = getSaveFolder();
        if (romFolder == null) return;
        final boolean[] stop = {false};
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("Copying the music pack")
                .setMessage("Starting\u2026")
                .setCancelable(false)
                .setNegativeButton("Stop", (d, w) -> stop[0] = true)
                .show();
        getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        new Thread(() -> {
            String message;
            ContentResolver resolver = getContentResolver();
            long[] last = {0};
            MusicPack.Progress progress = (files, bytes) -> {
                long now = System.currentTimeMillis();
                if (now - last[0] > 250) {
                    last[0] = now;
                    String text = files + " files, " + (bytes >> 20) + " MB copied\u2026";
                    runOnUiThread(() -> dialog.setMessage(text));
                }
                return !stop[0];
            };
            try {
                Uri folder = MusicPack.freshFolder(resolver, romFolder);
                MusicPack.Result result = isFolder ? MusicPack.fromFolder(resolver, source, folder, progress)
                        : MusicPack.fromZip(resolver, source, folder, progress);
                if (result.name == null || result.tracks == 0) {
                    MusicPack.remove(resolver, romFolder);
                    message = "No music pack there (it needs a .msu file and .pcm files)";
                } else {
                    String name = result.name + " (" + result.tracks + " tracks)";
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(PREF_MUSIC_PACK, name).apply();
                    message = "Music pack added: " + name;
                }
            } catch (IOException | SecurityException | IllegalArgumentException e) {
                try {
                    MusicPack.remove(resolver, romFolder);
                } catch (IOException | RuntimeException ignored) {
                }
                getSharedPreferences(PREFS, MODE_PRIVATE).edit().remove(PREF_MUSIC_PACK).apply();
                message = stop[0] ? "Stopped: no music pack" : "Copying the music pack failed: " + e.getMessage();
            }
            final String toast = message;
            runOnUiThread(() -> {
                getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                dialog.dismiss();
                refreshSaveFolderBar();
                Toast.makeText(this, toast, Toast.LENGTH_LONG).show();
            });
        }).start();
    }

    private void removeMusicPack() {
        new AlertDialog.Builder(this)
                .setMessage("Remove the music pack from your ROM folder?")
                .setPositiveButton("Remove", (d, w) -> new Thread(() -> {
                    Uri romFolder = getSaveFolder();
                    try {
                        if (romFolder != null) MusicPack.remove(getContentResolver(), romFolder);
                    } catch (IOException | RuntimeException ignored) {
                    }
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().remove(PREF_MUSIC_PACK).apply();
                    runOnUiThread(this::refreshSaveFolderBar);
                }).start())
                .setNegativeButton("Cancel", null)
                .show();
    }

    private void refreshSaveFolderBar() {
        if (webView != null) webView.evaluateJavascript("window.ladxrRefreshSaveFolder && ladxrRefreshSaveFolder()", null);
    }

    static String mimeTypeFor(String path) {
        int dot = path.lastIndexOf('.');
        if (dot < 0) return "application/octet-stream";
        String type = MIME_TYPES.get(path.substring(dot + 1).toLowerCase(Locale.ROOT));
        return type != null ? type : "application/octet-stream";
    }

    /** Lets the player name the ROM; the .gbc extension is kept. */
    private void askRomName(String filename, java.util.function.Consumer<String> then) {
        String base = filename.substring(0, filename.length() - 4);
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setText(base);
        input.selectAll();
        int pad = (int) (20 * getResources().getDisplayMetrics().density);
        FrameLayout box = new FrameLayout(this);
        box.setPadding(pad, pad / 2, pad, 0);
        box.addView(input);
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("Name the ROM")
                .setView(box)
                .setPositiveButton("Save", (d, which) -> {
                    String name = input.getText().toString().trim().replaceAll("[\\\\/:*?\"<>|]", "_");
                    if (name.toLowerCase(Locale.ROOT).endsWith(".gbc")) name = name.substring(0, name.length() - 4);
                    then.accept((name.isEmpty() ? base : name) + ".gbc");
                })
                .setNegativeButton("Cancel", (d, which) ->
                        Toast.makeText(this, "The ROM was not saved", Toast.LENGTH_SHORT).show())
                .create();
        dialog.getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
        dialog.show();
    }

    private void save(String filename, String mime, byte[] bytes) {
        Uri folder = getSaveFolder();
        if (folder != null) {
            saveToFolder(folder, filename, mime, bytes);
            return;
        }
        pendingSaveData = bytes;
        pendingSaveName = filename;
        pendingSaveMime = mime;
        new AlertDialog.Builder(MainActivity.this)
                .setTitle("Save " + filename)
                .setItems(new CharSequence[]{
                        "Choose a folder (save every ROM there from now on)",
                        "Save this file only"}, (dialog, which) -> {
                    if (which == 0) pickSaveFolder();
                    else askForFile();
                })
                .setOnCancelListener(dialog -> clearPendingSave())
                .show();
    }

    private static final String[][] RETROARCH_PACKAGES = {
            {"com.retroarch.aarch64", "64-bit"}, {"com.retroarch", ""}, {"com.retroarch.ra32", "32-bit"}};
    private static final String RELEASES_PAGE = "github.com/metalbanman1/LADXR-APK/releases";

    /** The installed RetroArch that can load our core (not the Play Store one if another is there), or null. */
    private String findRetroArch() {
        android.content.pm.PackageManager pm = getPackageManager();
        String fallback = null;
        for (String[] candidate : RETROARCH_PACKAGES) {
            try {
                pm.getPackageInfo(candidate[0], 0);
            } catch (android.content.pm.PackageManager.NameNotFoundException e) {
                continue;
            }
            String installer = null;
            try {
                if (Build.VERSION.SDK_INT >= 30) installer = pm.getInstallSourceInfo(candidate[0]).getInstallingPackageName();
                else installer = pm.getInstallerPackageName(candidate[0]);
            } catch (Exception ignored) {
            }
            if (!"com.android.vending".equals(installer)) return candidate[0];
            if (fallback == null) fallback = candidate[0];
        }
        return fallback;
    }

    /** File system path of a saved document (RetroArch needs one), or null when the location has none. */
    private static String filePath(Uri document) {
        String id;
        try {
            id = DocumentsContract.getDocumentId(document);
        } catch (IllegalArgumentException e) {
            return null;
        }
        int colon = id.indexOf(':');
        if (colon < 0) return null;
        String volume = id.substring(0, colon), path = id.substring(colon + 1);
        if (volume.equals("primary")) return android.os.Environment.getExternalStorageDirectory().getPath() + "/" + path;
        if (volume.matches("[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}")) return "/storage/" + volume + "/" + path;
        return null;
    }

    /** After a ROM was saved: offer to play it in RetroArch (when installed), else just say it was saved. */
    private void offerPlay(Uri saved, String message) {
        String retroarch = findRetroArch();
        String path = filePath(saved);
        if (retroarch == null || path == null) {
            Toast.makeText(this, message, Toast.LENGTH_LONG).show();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle(message)
                .setPositiveButton("Play in RetroArch", (d, which) -> playInRetroArch(retroarch, path))
                .setNegativeButton("Close", null)
                .show();
    }

    /** Starts RetroArch with the ROM and the SameBoy core, the way Android frontends launch it. */
    private void playInRetroArch(String pkg, String romPath) {
        String storage = android.os.Environment.getExternalStorageDirectory().getPath();
        Intent intent = new Intent(Intent.ACTION_MAIN);
        intent.setComponent(new android.content.ComponentName(pkg, "com.retroarch.browser.retroactivity.RetroActivityFuture"));
        intent.putExtra("ROM", romPath);
        intent.putExtra("LIBRETRO", "/data/data/" + pkg + "/cores/sameboy_libretro_android.so");
        intent.putExtra("CONFIGFILE", storage + "/Android/data/" + pkg + "/files/retroarch.cfg");
        intent.putExtra("IME", android.provider.Settings.Secure.getString(getContentResolver(), android.provider.Settings.Secure.DEFAULT_INPUT_METHOD));
        intent.putExtra("DATADIR", "/data/data/" + pkg);
        intent.putExtra("SDCARD", storage);
        intent.putExtra("EXTERNAL", storage + "/Android/data/" + pkg + "/files");
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        try {
            startActivity(intent);
        } catch (ActivityNotFoundException | SecurityException e) {
            Toast.makeText(this, "Could not start RetroArch. Open the ROM from RetroArch instead.", Toast.LENGTH_LONG).show();
        }
    }

    /** Setup checklist for playing the ROMs in RetroArch. Only reads which RetroArch is installed and where from. */
    private void showRetroArchSetup() {
        android.content.pm.PackageManager pm = getPackageManager();
        String found = null, kind = null;
        boolean fromPlay = false;
        for (String[] candidate : RETROARCH_PACKAGES) {
            try {
                pm.getPackageInfo(candidate[0], 0);
            } catch (android.content.pm.PackageManager.NameNotFoundException e) {
                continue;
            }
            found = candidate[0];
            kind = candidate[1];
            String installer = null;
            try {
                if (Build.VERSION.SDK_INT >= 30) installer = pm.getInstallSourceInfo(found).getInstallingPackageName();
                else installer = pm.getInstallerPackageName(found);
            } catch (Exception ignored) {
            }
            fromPlay = "com.android.vending".equals(installer);
            if (!fromPlay) break;  // prefer a RetroArch that can install cores
        }
        Uri folder = getSaveFolder();
        boolean is32 = "32-bit".equals(kind);

        StringBuilder text = new StringBuilder();
        if (found == null) {
            text.append("\u274C RetroArch is not installed.\n    Get it from retroarch.com (Download \u2192 Android). The Play Store version cannot install cores.\n\n");
        } else if (fromPlay) {
            text.append("\u274C RetroArch is the Play Store version, which cannot install cores.\n    Install the one from retroarch.com instead (Download \u2192 Android).\n\n");
        } else {
            text.append("\u2705 RetroArch is installed").append(kind.isEmpty() ? "" : " (" + kind + ")").append(".\n\n");
        }
        if (folder != null) {
            text.append("\u2705 ROMs are saved to ").append(folderName(folder)).append(".\n\n");
        } else {
            text.append("\u274C No ROM folder chosen yet. Tap \"Choose a folder\" at the top of the app.\n\n");
        }
        text.append("Do these once in RetroArch:\n\n");
        text.append("1. Install the core: download ")
                .append(is32 ? "sameboy_libretro_android_armv7.zip (unzip it)" : "sameboy_libretro_android.so")
                .append(" from ").append(RELEASES_PAGE)
                .append(", then in RetroArch: Load Core \u2192 Install or Restore a Core \u2192 pick the file.\n\n");
        text.append("2. Let RetroArch see your ROMs: Android Settings \u2192 Apps \u2192 RetroArch \u2192 Permissions \u2192 Files: allow access to all files (on some phones: Settings \u2192 Apps \u2192 Special app access \u2192 All files access).\n\n");
        text.append("3. Play: Load Content \u2192 ").append(folder != null ? folderName(folder) : "your ROM folder")
                .append(" \u2192 pick the ROM \u2192 SameBoy.\n\n");
        text.append("Don't use Online Updater \u2192 Update Installed Cores: it replaces this core with the normal SameBoy (install this one again if it happens).");

        android.widget.TextView view = new android.widget.TextView(this);
        view.setText(text);
        view.setTextIsSelectable(true);
        int pad = (int) (20 * getResources().getDisplayMetrics().density);
        view.setPadding(pad, pad / 2, pad, 0);
        android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        scroll.addView(view);
        new AlertDialog.Builder(this)
                .setTitle("RetroArch setup")
                .setView(scroll)
                .setPositiveButton("Close", null)
                .setNeutralButton("Check again", (d, which) -> showRetroArchSetup())
                .show();
    }

    /** Called from assets/web/js/android-bridge.js */
    private class Bridge {
        @JavascriptInterface
        public void saveFile(String filename, String base64, String mimeType) {
            final byte[] bytes = Base64.decode(base64, Base64.DEFAULT);
            final String mime = mimeType == null || mimeType.isEmpty() ? "application/octet-stream" : mimeType;
            runOnUiThread(() -> {
                if (filename.toLowerCase(Locale.ROOT).endsWith(".gbc")) askRomName(filename, name -> save(name, mime, bytes));
                else save(filename, mime, bytes);
            });
        }

        /** Name of the save folder, or "" when none is set. */
        @JavascriptInterface
        public String getSaveFolderName() {
            Uri folder = getSaveFolder();
            return folder == null ? "" : folderName(folder);
        }

        @JavascriptInterface
        public void copyText(String text) {
            runOnUiThread(() -> {
                android.content.ClipboardManager clipboard = (android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                clipboard.setPrimaryClip(android.content.ClipData.newPlainText("LADXR settings", text));
                Toast.makeText(MainActivity.this, "Copied", Toast.LENGTH_SHORT).show();
            });
        }

        @JavascriptInterface
        public void shareText(String text) {
            runOnUiThread(() -> {
                Intent send = new Intent(Intent.ACTION_SEND);
                send.setType("text/plain");
                send.putExtra(Intent.EXTRA_TEXT, text);
                try {
                    startActivity(Intent.createChooser(send, "Share settings"));
                } catch (ActivityNotFoundException e) {
                    Toast.makeText(MainActivity.this, "No app to share with", Toast.LENGTH_SHORT).show();
                }
            });
        }

        /** Whether the phone is in dark mode (for the page's "Theme: System"). */
        @JavascriptInterface
        public boolean isSystemDark() {
            int night = getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_NIGHT_MASK;
            return night == android.content.res.Configuration.UI_MODE_NIGHT_YES;
        }

        /** The randomizer settings (short settings string), kept across app restarts. */
        @JavascriptInterface
        public String loadSettings() {
            return getSharedPreferences(PREFS, MODE_PRIVATE).getString(PREF_SETTINGS, "");
        }

        @JavascriptInterface
        @SuppressWarnings("ApplySharedPref")
        public void saveSettings(String settings) {
            // commit(), not apply(): written right away, so a force close right after a change keeps it
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(PREF_SETTINGS, settings == null ? "" : settings).commit();
        }

        /** Opens the system file picker for the page's file input with this id. */
        @JavascriptInterface
        public void pickFile(String inputId) {
            runOnUiThread(() -> pickFileFor(inputId));
        }

        @JavascriptInterface
        public void showRetroArchSetup() {
            runOnUiThread(MainActivity.this::showRetroArchSetup);
        }

        /** The music pack in the ROM folder ("name (N tracks)"), or "". */
        @JavascriptInterface
        public String getMusicPackName() {
            Uri folder = getSaveFolder();
            if (folder == null) return "";
            try {
                if (!MusicPack.exists(getContentResolver(), folder)) return "";
            } catch (RuntimeException e) {
                return "";
            }
            String name = getSharedPreferences(PREFS, MODE_PRIVATE).getString(PREF_MUSIC_PACK, "");
            return name.isEmpty() ? MusicPack.FOLDER : name;
        }

        @JavascriptInterface
        public void addMusicPack() {
            runOnUiThread(MainActivity.this::chooseMusicPack);
        }

        @JavascriptInterface
        public void removeMusicPack() {
            runOnUiThread(MainActivity.this::removeMusicPack);
        }

        @JavascriptInterface
        public void chooseSaveFolder() {
            runOnUiThread(MainActivity.this::pickSaveFolder);
        }

        @JavascriptInterface
        public void clearSaveFolder() {
            runOnUiThread(() -> {
                getSharedPreferences(PREFS, MODE_PRIVATE).edit().remove(PREF_SAVE_FOLDER).apply();
                refreshSaveFolderBar();
            });
        }
    }

    private class AssetWebViewClient extends WebViewClient {
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (!ASSET_HOST.equals(url.getHost())) {
                return null;
            }
            String path = url.getPath();
            if (path == null || path.isEmpty() || path.equals("/")) {
                path = "/index.html";
            }
            if (path.contains("..")) {
                return notFound();
            }
            try {
                InputStream stream = getAssets().open(ASSET_ROOT + path);
                String mime = mimeTypeFor(path);
                String encoding = mime.startsWith("text/") || mime.endsWith("json") ? "utf-8" : null;
                WebResourceResponse response = new WebResourceResponse(mime, encoding, stream);
                Map<String, String> headers = new HashMap<>();
                headers.put("Cache-Control", "no-cache");
                headers.put("Access-Control-Allow-Origin", "*");
                response.setResponseHeaders(headers);
                return response;
            } catch (IOException e) {
                return notFound();
            }
        }

        private WebResourceResponse notFound() {
            return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found",
                    new HashMap<>(), new java.io.ByteArrayInputStream(new byte[0]));
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (ASSET_HOST.equals(url.getHost())) {
                return false;
            }
            // Links to the outside world (GitHub, Discord, trackers...) open in the browser.
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, url));
            } catch (ActivityNotFoundException ignored) {
            }
            return true;
        }
    }

    private class ChromeClient extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                         FileChooserParams params) {
            if (pendingFileCallback != null) {
                pendingFileCallback.onReceiveValue(null);
            }
            pendingFileCallback = callback;
            // ROMs (.gbc) have no registered MIME type, so allow any file.
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("*/*");
            try {
                startActivityForResult(intent, REQUEST_OPEN_FILE);
            } catch (ActivityNotFoundException e) {
                pendingFileCallback = null;
                Toast.makeText(MainActivity.this, "No file picker available", Toast.LENGTH_LONG).show();
                return false;
            }
            return true;
        }
    }
}
