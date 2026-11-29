// SPDX-License-Identifier: MIT
package org.staticrecompiler.launcher;

import android.content.ContentResolver;
import android.content.Intent;
import android.content.UriPermission;
import android.net.Uri;

/** Storage Access Framework helpers extracted from the project's launcher. */
public final class DocumentAccess {
    private DocumentAccess() { }

    /** The caller starts this intent and handles its activity result. */
    public static Intent openDocumentIntent(String mimeType) {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType(mimeType);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        return intent;
    }

    /** Checks persisted grants only; this does not prove a provider can still open the document. */
    public static boolean hasPersistedReadGrant(ContentResolver resolver, Uri uri) {
        for (UriPermission grant : resolver.getPersistedUriPermissions()) {
            if (grant.isReadPermission() && grant.getUri().equals(uri)) return true;
        }
        return false;
    }
}
