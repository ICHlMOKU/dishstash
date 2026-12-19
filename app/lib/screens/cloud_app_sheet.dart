import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// The services people can connect with their own account. Each needs this server's own sign-in app first,
/// made once by the admin in the service's developer site.
const cloudServices = {'gdrive': 'Google Drive', 'dropbox': 'Dropbox', 'onedrive': 'OneDrive'};

/// The admin's one-time steps for each service, with [redirect] (this server's own address for coming back
/// after signing in) to paste where it is asked for.
List<String> setupSteps(String service, String redirect) {
  final address = redirect.replaceFirst('/api/storage/callback', '');
  final host = Uri.tryParse(address)?.host ?? '';
  final labels = host.split('.');
  final domain = labels.length > 2 ? labels.sublist(labels.length - 2).join('.') : host;
  return _steps(service, redirect, address, domain);
}

List<String> _steps(String service, String redirect, String address, String domain) => switch (service) {
      'gdrive' => [
          'Open console.cloud.google.com and make a project (any name, such as Dishstash).',
          'APIs & Services → Library: turn on the Google Drive API.',
          'Google Auth Platform → Branding: the app name (Dishstash) and your email. Under App domain, the home '
              'page\n$address\nand the privacy policy\n$address/privacy\nUnder Authorized domains add $domain. '
              'Under Developer contact, your email. Save.',
          'Audience: External, then Publish app, so it is In production. In Testing, Google signs Dishstash out '
              'every 7 days.',
          'Data access → Add or remove scopes: add …/auth/drive.file (only the files Dishstash makes).',
          'Clients → Create client → Web application. Under Authorized redirect URIs add:\n$redirect',
          'Copy the Client ID and the Client secret into the boxes below.',
        ],
      'dropbox' => [
          'Open dropbox.com/developers/apps → Create app → Scoped access → App folder, and give it a name (such as '
              'Dishstash Sam; it has to be one nobody has used).',
          'Permissions: tick files.content.write and files.content.read, then Submit.',
          'Settings → Redirect URIs: add\n$redirect',
          'Settings → Development users: Enable additional users, so other people on your server can connect too '
              '(up to 500).',
          'Copy the App key and the App secret into the boxes below.',
        ],
      _ => [
          'Open entra.microsoft.com → App registrations → New registration. Name: Dishstash. Supported account '
              'types: accounts in any organizational directory and personal Microsoft accounts. Redirect URI: Web,\n'
              '$redirect',
          'API permissions → Add a permission → Microsoft Graph → Delegated: Files.ReadWrite.AppFolder, User.Read '
              'and offline_access.',
          'Certificates & secrets → New client secret (it lasts up to 24 months; make a new one before it runs '
              'out) and copy its Value.',
          'Copy the Application (client) ID from Overview and the secret Value into the boxes below.',
        ],
    };

/// Admin: set up (or change) this server's sign-in app for one service. Returns the server's new storage
/// state when saved.
Future<Map<String, dynamic>?> showCloudAppSheet(BuildContext context, String service, Map app) {
  return openSheet<Map<String, dynamic>>(context, (sheet) => _CloudAppSheet(service: service, app: app));
}

class _CloudAppSheet extends StatefulWidget {
  const _CloudAppSheet({required this.service, required this.app});

  final String service;
  final Map app;

  @override
  State<_CloudAppSheet> createState() => _CloudAppSheetState();
}

class _CloudAppSheetState extends State<_CloudAppSheet> {
  late final _id = TextEditingController(text: (widget.app['client_id'] ?? '').toString());
  final _secret = TextEditingController();
  bool _busy = false;
  String? _problem;

  @override
  void dispose() {
    _id.dispose();
    _secret.dispose();
    super.dispose();
  }

  Future<void> _save(String address) async {
    final hint = (widget.app['secret_hint'] ?? '').toString();
    if (_id.text.trim().isEmpty || (_secret.text.trim().isEmpty && hint.isEmpty)) {
      setState(() => _problem = 'Paste the client ID and the client secret.');
      return;
    }
    setState(() {
      _busy = true;
      _problem = null;
    });
    try {
      final saved = await AppScope.read(context).api.put('/api/storage/apps/${widget.service}', {
        'client_id': _id.text.trim(),
        'client_secret': _secret.text.trim(),
        'address': address,
      }) as Map;
      if (mounted) Navigator.of(context).pop(Map<String, dynamic>.from(saved));
    } catch (e) {
      if (mounted) setState(() => _problem = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final address = AppScope.of(context).api.baseUrl;
    final redirect = '$address/api/storage/callback';
    final secure = address.startsWith('https://');
    final name = cloudServices[widget.service] ?? widget.service;
    final hint = (widget.app['secret_hint'] ?? '').toString();
    final steps = setupSteps(widget.service, redirect);
    return SafeArea(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('$name sign-in app', style: theme.textTheme.headlineSmall),
            const SizedBox(height: 8),
            Text(
              'A one-time setup, so people on this server can connect their $name. It takes about five minutes '
              'in $name\'s developer site, on a computer.',
              style: theme.textTheme.bodyMedium,
            ),
            if (!secure) ...[
              const SizedBox(height: 12),
              Text(
                'This phone is connected with a home-network address. $name only sends people back to an https '
                'address: connect the app with your server\'s https address first (Settings → Use a different server).',
                key: const ValueKey('cloud-app-https'),
                style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.error),
              ),
            ],
            const SizedBox(height: 16),
            for (var i = 0; i < steps.length; i++)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      width: 26,
                      height: 26,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(color: theme.colorScheme.primaryContainer, shape: BoxShape.circle),
                      child: Text('${i + 1}', style: theme.textTheme.labelLarge?.copyWith(color: theme.colorScheme.onPrimaryContainer)),
                    ),
                    const SizedBox(width: 12),
                    Expanded(child: SelectableText(steps[i], style: theme.textTheme.bodyMedium)),
                  ],
                ),
              ),
            OutlinedButton.icon(
              key: const ValueKey('copy-redirect'),
              onPressed: secure
                  ? () async {
                      await Clipboard.setData(ClipboardData(text: redirect));
                      if (context.mounted) showMessage(context, 'Copied the address to come back to.');
                    }
                  : null,
              icon: const Icon(Icons.copy_rounded),
              label: const Text('Copy the address to come back to'),
            ),
            const SizedBox(height: 16),
            TextField(
              key: const ValueKey('cloud-app-id'),
              controller: _id,
              autocorrect: false,
              decoration: fieldDecoration(context, label: widget.service == 'dropbox' ? 'App key' : 'Client ID'),
            ),
            const SizedBox(height: 12),
            TextField(
              key: const ValueKey('cloud-app-secret'),
              controller: _secret,
              autocorrect: false,
              obscureText: true,
              decoration: fieldDecoration(
                context,
                label: widget.service == 'dropbox' ? 'App secret' : 'Client secret',
                hint: hint.isEmpty ? null : 'Saved $hint. Leave empty to keep it.',
              ),
            ),
            if (_problem != null) ...[
              const SizedBox(height: 10),
              Text(_problem!, style: TextStyle(color: theme.colorScheme.error)),
            ],
            const SizedBox(height: 16),
            FilledButton(
              key: const ValueKey('cloud-app-save'),
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50), backgroundColor: Palette.saffron),
              onPressed: _busy || !secure ? null : () => _save(address),
              child: Text(_busy ? 'Saving…' : 'Save'),
            ),
          ],
        ),
      ),
    );
  }
}
