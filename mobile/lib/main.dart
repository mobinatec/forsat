import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:video_player/video_player.dart';
import 'package:geolocator/geolocator.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'api.dart';
import 'provider_service_areas.dart';
import 'support_screen.dart';
import 'call_screen.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const ForsatApp());
}

class ForsatApp extends StatelessWidget {
  const ForsatApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'فرصت', debugShowCheckedModeBanner: false,
    locale: const Locale('fa'), supportedLocales: const [Locale('fa'), Locale('en')],
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    theme: ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF087F72), brightness: Brightness.light),
      scaffoldBackgroundColor: const Color(0xFFF4F7F6),
      appBarTheme: const AppBarTheme(
        backgroundColor: Color(0xFFF4F7F6), foregroundColor: Color(0xFF153A36),
        elevation: 0, centerTitle: false,
      ),
      cardTheme: CardThemeData(
        color: Colors.white, elevation: 0, margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22),
          side: const BorderSide(color: Color(0xFFE7EEEB))),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: Colors.white, indicatorColor: const Color(0xFFD8F3EC),
        labelTextStyle: WidgetStateProperty.all(const TextStyle(fontWeight: FontWeight.w600)),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true, fillColor: Colors.white,
        contentPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 16),
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(18), borderSide: BorderSide.none),
        enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(18),
          borderSide: const BorderSide(color: Color(0xFFE5ECE9))),
        focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(18),
          borderSide: const BorderSide(color: Color(0xFF087F72), width: 1.5)),
      ),
    ),
    home: const Directionality(textDirection: TextDirection.rtl, child: AuthGate()),
  );
}

class AuthGate extends StatefulWidget {
  const AuthGate({super.key});
  @override
  State<AuthGate> createState() => _AuthGateState();
}
class _AuthGateState extends State<AuthGate> {
  final api = ForsatApi();
  bool signedIn = false;
  @override
  void initState() { super.initState(); _check(); }
  Future<void> _check() async {
    final value = await api.token;
    if (mounted) setState(() => signedIn = value != null);
  }
  Future<bool> _login({String role = 'customer'}) async {
    final result = await Navigator.push<bool>(context, MaterialPageRoute(
      builder: (_) => LoginScreen(api: api, role: role),
    ));
    if (result == true && mounted) setState(() => signedIn = true);
    return result == true;
  }
  @override
  Widget build(BuildContext context) => HomeScreen(
    api: api,
    signedIn: signedIn,
    onRequireAuth: () => _login(),
    onSignUp: () async {
      final role = await showModalBottomSheet<String>(context: context,
        builder: (context) => Directionality(textDirection: TextDirection.rtl,
          child: SafeArea(child: Padding(padding: const EdgeInsets.all(20),
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text('ثبت‌نام در فرصت', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 8), const Text('نوع استفاده‌ات را انتخاب کن. بعداً هم می‌توانی نقش دیگر را فعال کنی.'),
              const SizedBox(height: 16),
              FilledButton.icon(onPressed: () => Navigator.pop(context, 'customer'),
                icon: const Icon(Icons.person_outline), label: const Text('ثبت‌نام به‌عنوان کاربر')),
              const SizedBox(height: 8),
              OutlinedButton.icon(onPressed: () => Navigator.pop(context, 'provider'),
                icon: const Icon(Icons.handyman_outlined), label: const Text('ثبت‌نام به‌عنوان متخصص')),
            ]),
          )),
        ));
      if (role != null) await _login(role: role);
    },
    onSignOut: () async { await api.clearToken(); if (mounted) setState(() => signedIn = false); },
  );
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.api, this.role = 'customer'});
  final ForsatApi api; final String role;
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}
class _LoginScreenState extends State<LoginScreen> {
  final phone = TextEditingController(text: '+98'), code = TextEditingController();
  bool requested = false, busy = false, devAuthEnabled = false;
  final headline = TextEditingController(text: 'ارائه خدمات تخصصی');
  final bio = TextEditingController();
  String? error;
  @override
  void initState() { super.initState(); _loadAuthMode(); }
  Future<void> _loadAuthMode() async {
    try { final enabled = await widget.api.developmentLoginEnabled(); if (mounted) setState(() => devAuthEnabled = enabled); }
    catch (_) { if (mounted) setState(() => devAuthEnabled = false); }
  }
  @override
  void dispose() { phone.dispose(); code.dispose(); headline.dispose(); bio.dispose(); super.dispose(); }

  Future<void> _run(Future<void> Function() action) async {
    setState(() { busy = true; error = null; });
    try { await action(); }
    on ApiException catch (e) { if (mounted) setState(() => error = e.message); }
    catch (_) { if (mounted) setState(() => error = 'ارتباط با سرور برقرار نشد. نشانی API را بررسی کنید.'); }
    finally { if (mounted) setState(() => busy = false); }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(child: Center(child: SingleChildScrollView(
      padding: const EdgeInsets.all(24),
      child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 440),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Container(height: 76, width: 76,
            decoration: BoxDecoration(color: Theme.of(context).colorScheme.primary, borderRadius: BorderRadius.circular(24)),
            child: const Icon(Icons.handyman_rounded, color: Colors.white, size: 38)),
          const SizedBox(height: 24),
          Text('فرصت', style: Theme.of(context).textTheme.headlineLarge?.copyWith(fontWeight: FontWeight.bold)),
          const SizedBox(height: 8),
          const Text('خدمات موردنیازت را پیدا کن؛ مهارتت را به فرصت تبدیل کن.',
            style: TextStyle(color: Colors.black54)),
          const SizedBox(height: 20),
          Text(widget.role == 'provider' ? 'ساخت حساب متخصص' : 'ورود یا ساخت حساب کاربری',
            style: const TextStyle(fontWeight: FontWeight.bold)),
          if (widget.role == 'provider' && !requested) ...[
            const SizedBox(height: 12),
            TextField(controller: headline, decoration: const InputDecoration(labelText: 'عنوان تخصصی شما')),
            const SizedBox(height: 10),
            TextField(controller: bio, maxLines: 3, decoration: const InputDecoration(labelText: 'معرفی کوتاه (اختیاری)')),
          ],
          const SizedBox(height: 16),
          TextField(controller: phone, keyboardType: TextInputType.phone, textDirection: TextDirection.ltr,
            decoration: const InputDecoration(labelText: 'شماره موبایل با کد کشور', hintText: '+989120000000')),
          if (requested) ...[
            const SizedBox(height: 14),
            TextField(controller: code, keyboardType: TextInputType.number, textDirection: TextDirection.ltr,
              maxLength: 6, decoration: const InputDecoration(labelText: 'کد تأیید شش‌رقمی')),
          ],
          if (error != null) Padding(padding: const EdgeInsets.only(top: 10),
            child: Text(error!, style: const TextStyle(color: Colors.red))),
          const SizedBox(height: 18),
          FilledButton(
            onPressed: busy ? null : () => _run(() async {
              if (devAuthEnabled) {
                await widget.api.developmentLogin(phone.text.trim());
                if (widget.role == 'provider') {
                  await widget.api.createProviderProfile(headline: headline.text.trim(), bio: bio.text.trim());
                }
                if (mounted) Navigator.pop(context, true);
              } else if (!requested) {
                await widget.api.requestOtp(phone.text.trim());
                if (mounted) setState(() => requested = true);
              } else {
                await widget.api.verifyOtp(phone.text.trim(), code.text.trim());
                if (widget.role == 'provider') {
                  await widget.api.createProviderProfile(headline: headline.text.trim(), bio: bio.text.trim());
                }
                if (mounted) Navigator.pop(context, true);
              }
            }),
            child: Padding(padding: const EdgeInsets.all(14),
              child: busy ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2))
                : Text(devAuthEnabled ? 'ورود آزمایشی بدون کد' : requested ? 'تأیید و ورود' : 'دریافت کد ورود')),
          ),
          if (devAuthEnabled) const Padding(padding: EdgeInsets.only(top: 10), child: Text('محیط توسعه: بدون ارسال پیامک و بدون هزینه', style: TextStyle(color: Colors.teal, fontSize: 12))),
          if (requested) TextButton(
            onPressed: busy ? null : () => setState(() { requested = false; code.clear(); }),
            child: const Text('اصلاح شماره موبایل')),
          const SizedBox(height: 10),
        ]),
      ),
    ))),
  );
}


class PortfolioVideoPlayer extends StatefulWidget {
  const PortfolioVideoPlayer({super.key, required this.url});
  final Uri url;
  @override
  State<PortfolioVideoPlayer> createState() => _PortfolioVideoPlayerState();
}

class _PortfolioVideoPlayerState extends State<PortfolioVideoPlayer> {
  late final VideoPlayerController controller;
  @override
  void initState() { super.initState(); controller = VideoPlayerController.networkUrl(widget.url)..initialize().then((_) { if (mounted) setState(() {}); }); }
  @override
  void dispose() { controller.dispose(); super.dispose(); }
  @override
  Widget build(BuildContext context) => controller.value.isInitialized
    ? AspectRatio(aspectRatio: controller.value.aspectRatio, child: Stack(alignment: Alignment.center, children: [
        VideoPlayer(controller),
        IconButton.filled(onPressed: () { setState(() { if (controller.value.isPlaying) { controller.pause(); } else { controller.play(); } }); }, icon: Icon(controller.value.isPlaying ? Icons.pause : Icons.play_arrow), iconSize: 36),
      ]))
    : const SizedBox(height: 180, child: Center(child: CircularProgressIndicator()));
}

class ProviderPortfolioScreen extends StatefulWidget {
  const ProviderPortfolioScreen({super.key, required this.api});
  final ForsatApi api;
  @override
  State<ProviderPortfolioScreen> createState() => _ProviderPortfolioScreenState();
}

class _ProviderPortfolioScreenState extends State<ProviderPortfolioScreen> {
  late Future<List<dynamic>> items;
  bool busy = false;
  final picker = ImagePicker();
  @override
  void initState() { super.initState(); items = widget.api.myPortfolio(); }
  void reload() => setState(() { items = widget.api.myPortfolio(); });

  Future<void> addItem() async {
    final title = TextEditingController();
    final category = TextEditingController(text: 'سایر');
    final description = TextEditingController();
    XFile? selected;
    String kind = 'image';
    final data = await showModalBottomSheet<Map<String, String>>(
      context: context, isScrollControlled: true,
      builder: (context) => StatefulBuilder(builder: (context, setSheetState) => Directionality(
        textDirection: TextDirection.rtl,
        child: Padding(
          padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(context).viewInsets.bottom + 24),
          child: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text('افزودن نمونه‌کار', style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 12),
            TextField(controller: title, decoration: const InputDecoration(labelText: 'عنوان پروژه')),
            const SizedBox(height: 8),
            TextField(controller: category, decoration: const InputDecoration(labelText: 'دسته‌بندی')),
            const SizedBox(height: 8),
            TextField(controller: description, maxLines: 3, decoration: const InputDecoration(labelText: 'توضیحات')),
            const SizedBox(height: 12),
            SegmentedButton<String>(
              segments: const [ButtonSegment(value: 'image', label: Text('عکس'), icon: Icon(Icons.image)), ButtonSegment(value: 'video', label: Text('ویدئو'), icon: Icon(Icons.videocam))],
              selected: {kind}, onSelectionChanged: (v) => setSheetState(() { kind = v.first; selected = null; }),
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: () async {
                final file = kind == 'image'
                  ? await picker.pickImage(source: ImageSource.gallery, imageQuality: 90)
                  : await picker.pickVideo(source: ImageSource.gallery, maxDuration: const Duration(minutes: 3));
                if (file != null) setSheetState(() => selected = file);
              },
              icon: const Icon(Icons.photo_library_outlined),
              label: Text(selected?.name ?? 'انتخاب فایل از گالری'),
            ),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: selected != null && title.text.trim().length >= 2 && category.text.trim().length >= 2
                ? () => Navigator.pop(context, {'title': title.text.trim(), 'category': category.text.trim(), 'description': description.text.trim(), 'path': selected!.path})
                : null,
              child: const Text('بارگذاری نمونه‌کار'),
            ),
          ])),
        ),
      )),
    );
    title.dispose(); category.dispose(); description.dispose();
    if (data == null) return;
    setState(() => busy = true);
    try {
      await widget.api.uploadPortfolioItem(title: data['title']!, category: data['category']!, description: data['description'], filePath: data['path']!);
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('نمونه‌کار بارگذاری شد.')));
      reload();
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('بارگذاری ناموفق بود؛ فرمت یا حجم فایل را بررسی کنید.')));
    } finally { if (mounted) setState(() => busy = false); }
  }

  Future<void> editItem(Map<String, dynamic> item) async {
    final title = TextEditingController(text: item['title']?.toString() ?? '');
    final category = TextEditingController(text: item['category']?.toString() ?? '');
    final description = TextEditingController(text: item['description']?.toString() ?? '');
    final saved = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
      title: const Text('ویرایش نمونه‌کار'),
      content: Column(mainAxisSize: MainAxisSize.min, children: [
        TextField(controller: title, decoration: const InputDecoration(labelText: 'عنوان')),
        TextField(controller: category, decoration: const InputDecoration(labelText: 'دسته‌بندی')),
        TextField(controller: description, maxLines: 3, decoration: const InputDecoration(labelText: 'توضیحات')),
      ]),
      actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('انصراف')),
        FilledButton(onPressed: () => Navigator.pop(context, title.text.trim().length >= 2 && category.text.trim().length >= 2), child: const Text('ذخیره'))],
    ));
    if (saved == true) {
      try { await widget.api.updatePortfolioItem(item['id'].toString(), title: title.text.trim(), category: category.text.trim(), description: description.text.trim()); reload(); }
      on ApiException catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message))); }
    }
    title.dispose(); category.dispose(); description.dispose();
  }

  Future<void> deleteItem(Map<String, dynamic> item) async {
    final ok = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
      title: const Text('حذف نمونه‌کار'), content: Text('«${item['title']}» حذف شود؟'),
      actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('انصراف')), FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('حذف'))],
    ));
    if (ok != true) return;
    try { await widget.api.deletePortfolioItem(item['id'].toString()); reload(); }
    on ApiException catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message))); }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('مدیریت نمونه‌کارها')),
    floatingActionButton: FloatingActionButton.extended(onPressed: busy ? null : addItem, icon: const Icon(Icons.add_photo_alternate_outlined), label: const Text('افزودن نمونه‌کار')),
    body: busy ? const Center(child: CircularProgressIndicator()) : FutureBuilder<List<dynamic>>(
      future: items, builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) return const Center(child: CircularProgressIndicator());
        if (snapshot.hasError) return Center(child: TextButton(onPressed: reload, child: const Text('خطا در دریافت؛ تلاش دوباره')));
        final rows = snapshot.data ?? const [];
        if (rows.isEmpty) return const Center(child: Text('هنوز نمونه‌کاری ثبت نکرده‌اید.')) ;
        return RefreshIndicator(onRefresh: () async => reload(), child: ListView(padding: const EdgeInsets.fromLTRB(16, 16, 16, 100), children: rows.map((raw) {
          final item = Map<String, dynamic>.from(raw as Map);
          final isImage = item['media_type'] == 'image';
          final url = widget.api.mediaUri(item['url'].toString());
          return Card(margin: const EdgeInsets.only(bottom: 10), child: ListTile(
            leading: isImage ? ClipRRect(borderRadius: BorderRadius.circular(8), child: Image.network(url.toString(), width: 58, height: 58, fit: BoxFit.cover, errorBuilder: (_, __, ___) => const Icon(Icons.broken_image))) : const Icon(Icons.play_circle_outline, size: 38),
            title: Text(item['title']?.toString() ?? 'پروژه'), subtitle: Text('${item['category']} · ${isImage ? 'عکس' : 'ویدئو'}'),
            trailing: Row(mainAxisSize: MainAxisSize.min, children: [IconButton(onPressed: () => editItem(item), icon: const Icon(Icons.edit_outlined)), IconButton(onPressed: () => deleteItem(item), icon: const Icon(Icons.delete_outline, color: Colors.redAccent))]),
            onTap: !isImage ? () => showDialog<void>(context: context, builder: (context) => Dialog(child: Padding(padding: const EdgeInsets.all(12), child: PortfolioVideoPlayer(url: url)))) : null,
          ));
        }).toList()));
      },
    ),
  );
}

class ProviderInquiryScreen extends StatefulWidget {
  const ProviderInquiryScreen({super.key, required this.api, required this.providerId});
  final ForsatApi api;
  final String providerId;
  @override
  State<ProviderInquiryScreen> createState() => _ProviderInquiryScreenState();
}

class _ProviderInquiryScreenState extends State<ProviderInquiryScreen> {
  late Future<Map<String, dynamic>> profile;
  @override
  void initState() { super.initState(); profile = widget.api.publicProviderProfile(widget.providerId); }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('استعلام و سوابق متخصص')),
    body: FutureBuilder<Map<String, dynamic>>(
      future: profile,
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) return const Center(child: CircularProgressIndicator());
        if (snapshot.hasError || !snapshot.hasData) return Center(child: Padding(
          padding: const EdgeInsets.all(24), child: Column(mainAxisSize: MainAxisSize.min, children: [
            const Icon(Icons.info_outline, size: 42), const SizedBox(height: 12),
            const Text('اطلاعات عمومی این متخصص در دسترس نیست.'),
            TextButton(onPressed: () => setState(() { profile = widget.api.publicProviderProfile(widget.providerId); }), child: const Text('تلاش دوباره')),
          ]),
        ));
        final p = snapshot.data!;
        final services = (p['services'] as List? ?? const []);
        final reviews = (p['reviews'] as List? ?? const []);
        final rating = p['average_rating'];
        final satisfaction = p['customer_satisfaction_percent'];
        final verified = p['is_verified'] == true;
        return ListView(padding: const EdgeInsets.all(18), children: [
          Card(child: Padding(padding: const EdgeInsets.all(18), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              CircleAvatar(radius: 28, child: Text(((p['display_name'] ?? 'م').toString().isEmpty ? 'م' : (p['display_name'] ?? 'م').toString().substring(0, 1)))),
              const SizedBox(width: 12),
              Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(p['display_name']?.toString() ?? 'متخصص فرصت', style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 18)),
                Text(p['headline']?.toString() ?? 'عنوان تخصصی ثبت نشده', style: const TextStyle(color: Colors.black54)),
              ])),
              Icon(verified ? Icons.verified : Icons.pending_outlined, color: verified ? Colors.teal : Colors.orange),
            ]),
            const SizedBox(height: 12),
            Text(verified ? 'هویت و مدارک توسط فرصت تأیید شده' : 'تأیید هویت/مدارک هنوز نهایی نشده', style: TextStyle(color: verified ? Colors.teal : Colors.orange, fontWeight: FontWeight.w700)),
            const SizedBox(height: 12),
            Text(p['bio']?.toString().isNotEmpty == true ? p['bio'].toString() : 'متخصص هنوز بیوگرافی خود را تکمیل نکرده است.'),
            const SizedBox(height: 12),
            Text(p['is_accepting_orders'] == true ? 'وضعیت: پذیرش درخواست فعال' : 'وضعیت: فعلاً درخواست جدید نمی‌پذیرد'),
          ]))),
          const SizedBox(height: 12),
          Row(children: [
            Expanded(child: _metric('امتیاز', rating == null ? '—' : '★ $rating')),
            const SizedBox(width: 8),
            Expanded(child: _metric('رضایت مشتری', satisfaction == null ? '—' : '$satisfaction٪')),
            const SizedBox(width: 8),
            Expanded(child: _metric('سفارش تکمیل‌شده', '${p['completed_orders'] ?? 0}')),
          ]),
          const SizedBox(height: 8),
          Text('نظر ثبت‌شده: ${p['review_count'] ?? 0}', style: const TextStyle(color: Colors.black54)),
          const SizedBox(height: 18),
          Text('خدمات فعال متخصص', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold)),
          if (services.isEmpty) const ListTile(title: Text('خدمتی برای نمایش ثبت نشده است.')),
          ...services.map((raw) { final s = Map<String, dynamic>.from(raw as Map); return ListTile(
            contentPadding: EdgeInsets.zero, leading: const Icon(Icons.handyman_outlined),
            title: Text(s['title']?.toString() ?? 'خدمت'),
            subtitle: Text({'fixed':'قیمت ثابت','hourly':'ساعتی','project':'پروژه‌ای','quote':'توافقی'}[s['pricing_mode']] ?? 'توافقی'),
          ); }),
          const SizedBox(height: 18),
          Text('نمونه‌کارهای متخصص', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold)),
          if ((p['portfolio'] as List? ?? const []).isEmpty)
            const ListTile(title: Text('هنوز نمونه‌کاری برای نمایش ثبت نشده است.')),
          ...((p['portfolio'] as List? ?? const []).map((raw) {
            final item = Map<String, dynamic>.from(raw as Map);
            final isImage = item['media_type'] == 'image';
            final uri = widget.api.mediaUri(item['url'].toString());
            return Card(margin: const EdgeInsets.only(top: 8), child: ListTile(
              leading: isImage ? ClipRRect(borderRadius: BorderRadius.circular(8), child: Image.network(uri.toString(), width: 56, height: 56, fit: BoxFit.cover)) : const Icon(Icons.play_circle_outline, size: 34),
              title: Text(item['title']?.toString() ?? 'پروژه'),
              subtitle: Text('${item['category']} · ${item['description'] ?? ''}'),
              onTap: !isImage ? () => showDialog<void>(context: context, builder: (context) => Dialog(child: Padding(padding: const EdgeInsets.all(12), child: PortfolioVideoPlayer(url: uri)))) : null,
            ));
          })),
          const SizedBox(height: 18),
          Text('نظرهای مشتریان', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold)),
          if (reviews.isEmpty) const ListTile(title: Text('هنوز نظری برای این متخصص ثبت نشده است.')),
          ...reviews.map((raw) { final r = Map<String, dynamic>.from(raw as Map); return Card(
            margin: const EdgeInsets.only(top: 8), child: ListTile(
              leading: const Icon(Icons.star, color: Colors.amber),
              title: Text('${r['rating']} از ۵'),
              subtitle: Text(r['comment']?.toString() ?? ''),
            ),
          ); }),
          const SizedBox(height: 12),
          const Text('آمار این صفحه فقط از سفارش‌ها و بازخوردهای ثبت‌شده در فرصت محاسبه می‌شود.', style: TextStyle(fontSize: 12, color: Colors.black54)),
        ]);
      },
    ),
  );

  Widget _metric(String label, String value) => Container(
    padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 8),
    decoration: BoxDecoration(color: const Color(0xFFEAF5F1), borderRadius: BorderRadius.circular(14)),
    child: Column(children: [
      Text(value, style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 17, color: Color(0xFF087F72))),
      const SizedBox(height: 4), Text(label, textAlign: TextAlign.center, style: const TextStyle(fontSize: 11)),
    ]),
  );
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.api, required this.onSignOut, required this.signedIn, required this.onRequireAuth, required this.onSignUp});
  final ForsatApi api; final VoidCallback onSignOut; final bool signedIn; final Future<bool> Function() onRequireAuth; final VoidCallback onSignUp;
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}
class _HomeScreenState extends State<HomeScreen> {
  int tab = 0;
  List<dynamic> categories = [], services = [], orders = [];
  String? categoryId, error;
  String search = '';
  bool loading = true;
  Position? currentPosition;
  List<dynamic> nearbyServices = [];
  bool locating = false;
  Future<Map<String, dynamic>>? loyaltyFuture;
  Future<Map<String, dynamic>>? walletFuture;
  Timer? _incomingCallTimer;
  Timer? _providerPresenceTimer;
  bool _incomingDialogOpen = false;
  final Set<String> _handledCallIds = {};
  List<dynamic> get visibleCategories => categories.where((item) => (item as Map)['parent_id']?.toString() == categoryId).toList();
  @override
  void initState() { super.initState(); _load(); if (widget.signedIn) { _startIncomingCallPolling(); _resumeProviderPresence(); } }

  @override
  void dispose() { _incomingCallTimer?.cancel(); _providerPresenceTimer?.cancel(); super.dispose(); }

  void _startIncomingCallPolling() {
    _incomingCallTimer?.cancel();
    _incomingCallTimer = Timer.periodic(const Duration(seconds: 3), (_) => _checkIncomingCalls());
    _checkIncomingCalls();
  }

  Future<void> _checkIncomingCalls() async {
    if (!mounted || !widget.signedIn || _incomingDialogOpen) return;
    try {
      final calls = await widget.api.incomingCalls();
      for (final raw in calls) {
        final call = Map<String, dynamic>.from(raw as Map);
        final id = call['id']?.toString() ?? '';
        if (id.isNotEmpty && !_handledCallIds.contains(id)) {
          _handledCallIds.add(id);
          await _showIncomingCall(call);
          break;
        }
      }
    } catch (_) { /* Incoming call polling is best-effort while the app is open. */ }
  }

  Future<void> _showIncomingCall(Map<String, dynamic> call) async {
    _incomingDialogOpen = true;
    Timer? ringtone;
    ringtone = Timer.periodic(const Duration(milliseconds: 1100), (_) {
      SystemSound.play(SystemSoundType.alert);
    });
    String? decision;
    try {
      decision = await showDialog<String>(context: context, barrierDismissible: false, builder: (context) => Directionality(
        textDirection: TextDirection.rtl,
        child: AlertDialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(26)),
          icon: const CircleAvatar(radius: 34, child: Icon(Icons.call, size: 32)),
          title: const Text('تماس ورودی فرصت', textAlign: TextAlign.center),
          content: const Text('یکی از طرفین سفارش برای هماهنگی خدمت با شما تماس می‌گیرد.', textAlign: TextAlign.center),
          actionsAlignment: MainAxisAlignment.spaceEvenly,
          actions: [
            FilledButton.icon(style: FilledButton.styleFrom(backgroundColor: Colors.red),
              onPressed: () => Navigator.pop(context, 'reject'), icon: const Icon(Icons.call_end), label: const Text('رد تماس')),
            FilledButton.icon(onPressed: () => Navigator.pop(context, 'accept'),
              icon: const Icon(Icons.call), label: const Text('پاسخ')),
          ],
        ),
      ));
    } finally {
      ringtone.cancel();
      _incomingDialogOpen = false;
    }
    if (decision == null || !mounted) return;
    try {
      await widget.api.respondToCall(call['id'].toString(), decision);
      if (decision == 'accept' && mounted) {
        await Navigator.push(context, MaterialPageRoute(builder: (_) => ForsatCallScreen(
          api: widget.api, callId: call['id'].toString(), isCaller: false,
        )));
      }
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Future<void> _startOrderCall(Map<String, dynamic> order) async {
    try {
      final call = await widget.api.createCall(order['id'].toString());
      if (!mounted) return;
      await Navigator.push(context, MaterialPageRoute(builder: (_) => ForsatCallScreen(
        api: widget.api, callId: call['id'].toString(), isCaller: true,
      )));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  @override
  void didUpdateWidget(covariant HomeScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.signedIn != widget.signedIn) {
      _load();
      if (widget.signedIn) { _startIncomingCallPolling(); } else { _incomingCallTimer?.cancel(); }
    }
  }

  Future<void> _load() async {
    setState(() { loading = true; error = null; });
    try {
      final result = await Future.wait([
        widget.api.categories(),
        widget.api.services(categoryId: categoryId, query: search),
        if (widget.signedIn) widget.api.orders() else Future.value(<dynamic>[]),
      ]);
      // Never substitute demo IDs for real database IDs. Orders created from demo
      // cards are rejected by the UUID-backed API and appear to the customer as lost requests.
      final loadedCategories = result[0];
      final loadedServices = result[1];
      if (mounted) setState(() { categories = loadedCategories; services = loadedServices; orders = result[2]; });
    } on ApiException catch (e) {
      if (mounted) setState(() => error = e.message);
    } catch (_) { if (mounted) setState(() => error = 'دریافت اطلاعات با خطا مواجه شد.'); }
    finally { if (mounted) setState(() => loading = false); }
  }

  Future<void> _locateAndFindNearby() async {
    setState(() => locating = true);
    try {
      if (!await Geolocator.isLocationServiceEnabled()) throw Exception('سرویس مکان‌یابی گوشی خاموش است.');
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) permission = await Geolocator.requestPermission();
      if (permission == LocationPermission.denied || permission == LocationPermission.deniedForever) throw Exception('برای یافتن متخصصان نزدیک، مجوز مکان لازم است.');
      final position = await Geolocator.getCurrentPosition();
      final found = await widget.api.nearbyServices(latitude: position.latitude, longitude: position.longitude);
      if (mounted) setState(() { currentPosition = position; nearbyServices = found; });
    } catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString().replaceFirst('Exception: ', '')))); }
    finally { if (mounted) setState(() => locating = false); }
  }

  List<String> _smartSuggestions(String text) {
    final q = text.toLowerCase();
    if (q.contains('آب') || q.contains('لوله') || q.contains('نشتی')) return ['لوله‌کشی و رفع نشتی', 'تعمیر شیرآلات', 'رفع گرفتگی فاضلاب'];
    if (q.contains('برق') || q.contains('لامپ') || q.contains('فیوز')) return ['برق‌کاری ساختمان', 'نصب روشنایی', 'عیب‌یابی برق'];
    if (q.contains('کولر') || q.contains('سرما') || q.contains('گرما')) return ['سرویس کولر', 'تعمیر سیستم سرمایش', 'نصب و سرویس پکیج'];
    if (q.contains('تمیز') || q.contains('نظافت')) return ['نظافت منزل', 'شست‌وشوی مبل', 'نظافت راه‌پله'];
    if (q.contains('کامپیوتر') || q.contains('لپ‌تاپ') || q.contains('شبکه')) return ['تعمیر کامپیوتر', 'تعمیر لپ‌تاپ', 'راه‌اندازی شبکه'];
    return ['تعمیرات منزل', 'نظافت و شست‌وشو', 'خدمات دیجیتال'];
  }

  void _openSmartAssistant() {
    final controller = TextEditingController();
    List<String> suggestions = [];
    bool aiBusy = false;
    String assistantMode = 'rules';
    showModalBottomSheet<void>(context: context, isScrollControlled: true, builder: (context) => StatefulBuilder(
      builder: (context, refresh) => Padding(padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(context).viewInsets.bottom + 24),
        child: Directionality(textDirection: TextDirection.rtl, child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const Text('دستیار هوشمند فرصت', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 19)),
          const SizedBox(height: 8), const Text('مشکلت را با زبان خودت توضیح بده تا خدمات مرتبط پیشنهاد شود.'),
          const SizedBox(height: 12), TextField(controller: controller, maxLines: 3, onChanged: (_) => refresh(() {}), decoration: const InputDecoration(hintText: 'مثلاً شیر آب آشپزخانه چکه می‌کند...')),
          const SizedBox(height: 8), FilledButton.icon(onPressed: aiBusy || controller.text.trim().length < 4 ? null : () async {
            refresh(() => aiBusy = true);
            try { final result = await widget.api.suggestServices(controller.text.trim()); refresh(() { suggestions = (result['suggestions'] as List? ?? []).map((v) => v.toString()).toList(); assistantMode = result['mode']?.toString() ?? 'rules'; }); }
            catch (_) { refresh(() { suggestions = _smartSuggestions(controller.text); assistantMode = 'rules'; }); }
            finally { refresh(() => aiBusy = false); }
          }, icon: aiBusy ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.auto_awesome), label: Text(aiBusy ? 'در حال تحلیل...' : 'تحلیل هوشمند درخواست')),
          if (suggestions.isNotEmpty) ...[
            Text(assistantMode == 'ai' ? 'پیشنهادهای هوش مصنوعی' : 'پیشنهادهای جایگزین', style: const TextStyle(fontWeight: FontWeight.w800)),
            ...suggestions.map((v) => ListTile(dense: true, leading: const Icon(Icons.lightbulb_outline), title: Text(v), onTap: () { search = v; Navigator.pop(context); _load(); })),
          ],
          const Text('در صورت تنظیم کلید امن سرویس هوش مصنوعی روی سرور، تحلیل با مدل انجام می‌شود؛ در غیر این صورت پیشنهاد جایگزین فعال است.', style: TextStyle(fontSize: 11, color: Colors.black54)),
        ])),
      ),
    ));
  }

  Future<void> _showNearbyProviders(String orderId) async {
    try {
      final rows = await widget.api.nearbyProviders(orderId);
      if (!mounted) return;
      await showModalBottomSheet<void>(
        context: context, isScrollControlled: true,
        builder: (context) => Directionality(
          textDirection: TextDirection.rtl,
          child: SafeArea(child: Padding(
            padding: const EdgeInsets.all(18),
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text('متخصصان آنلاین نزدیک شما', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 6),
              const Text('فهرست بر اساس فاصله و امتیاز عملکرد مرتب شده است. موقعیت دقیق شما برای متخصصان نمایش داده نمی‌شود.'),
              const SizedBox(height: 12),
              if (rows.isEmpty)
                const Padding(padding: EdgeInsets.all(24), child: Text('در حال حاضر متخصص آنلاین و واجد شرایطی در محدوده شما پیدا نشد. درخواست شما ثبت شده و می‌توانید وضعیت آن را در درخواست‌های من پیگیری کنید.'))
              else
                Flexible(child: ListView.separated(
                  shrinkWrap: true, itemCount: rows.length,
                  separatorBuilder: (_, __) => const Divider(height: 1),
                  itemBuilder: (context, index) {
                    final p = Map<String, dynamic>.from(rows[index] as Map);
                    final distance = (p['distance_meters'] as num?)?.toDouble() ?? 0;
                    final distanceText = distance >= 1000 ? (distance / 1000).toStringAsFixed(1) + ' کیلومتر' : distance.round().toString() + ' متر';
                    final tier = {'standard':'استاندارد','silver':'نقره‌ای','gold':'طلایی','diamond':'الماسی'}[p['tier']] ?? 'استاندارد';
                    return ListTile(
                      leading: CircleAvatar(
                        backgroundImage: p['avatar_url'] != null ? NetworkImage(widget.api.mediaUri(p['avatar_url'].toString()).toString()) : null,
                        child: p['avatar_url'] == null ? Text((p['full_name']?.toString().isNotEmpty == true ? p['full_name'].toString().substring(0,1) : 'م')) : null,
                      ),
                      title: Text(p['full_name']?.toString() ?? 'متخصص فرصت'),
                      subtitle: Text(p['service_title'].toString() + ' · ' + distanceText + ' · سطح ' + tier + ' · امتیاز ' + p['performance_score'].toString() + ' · کد ' + p['provider_id'].toString().replaceAll('-', '').substring(0, 8).toUpperCase()),
                      trailing: const Icon(Icons.verified_user_outlined, color: Colors.green),
                    );
                  },
                )),
              const SizedBox(height: 10),
              FilledButton(onPressed: () => Navigator.pop(context), child: const Text('متوجه شدم')),
            ]),
          )),
        ),
      );
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('دریافت متخصصان نزدیک انجام نشد.')));
    }
  }

  Future<void> _createGeneralOrder() async {
    final candidates = categories.where((raw) {
      final item = Map<String, dynamic>.from(raw as Map);
      if (item['parent_id'] == null) return false;
      return categoryId == null ||
          item['id'].toString() == categoryId ||
          item['parent_id']?.toString() == categoryId;
    }).toList();
    if (candidates.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('برای این بخش هنوز زیرشاخه خدمات تعریف نشده است.')));
      return;
    }
    final title = TextEditingController();
    final description = TextEditingController();
    String? selectedCategory = (candidates.first as Map)['id']?.toString();
    String mode = 'marketplace';
    final ok = await showModalBottomSheet<bool>(context: context, isScrollControlled: true,
      builder: (sheetContext) => StatefulBuilder(builder: (context, refresh) =>
        Directionality(textDirection: TextDirection.rtl,
          child: Padding(padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(context).viewInsets.bottom + 24),
            child: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text('ثبت درخواست آزاد', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 8),
              const Text('حتی اگر خدمت آماده‌ای در فهرست نیست، می‌توانی نیازت را ثبت کنی تا متخصصان همان دسته پیشنهاد بدهند.'),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                value: selectedCategory,
                decoration: const InputDecoration(labelText: 'نوع خدمت موردنیاز'),
                items: candidates.map((raw) { final item = Map<String, dynamic>.from(raw as Map); return DropdownMenuItem(value: item['id'].toString(), child: Text(item['title'].toString())); }).toList(),
                onChanged: (v) => refresh(() => selectedCategory = v),
              ),
              const SizedBox(height: 10),
              TextField(controller: title, maxLength: 180, decoration: const InputDecoration(labelText: 'عنوان درخواست')),
              const SizedBox(height: 10),
              TextField(controller: description, maxLines: 4, maxLength: 10000, decoration: const InputDecoration(labelText: 'شرح کار و جزئیات')),
              const SizedBox(height: 8),
              RadioListTile<String>(contentPadding: EdgeInsets.zero, value: 'marketplace', groupValue: mode,
                onChanged: (v) => refresh(() => mode = v!), title: const Text('دریافت پیشنهاد و مقایسه متخصصان')),
              RadioListTile<String>(contentPadding: EdgeInsets.zero, value: 'immediate', groupValue: mode,
                onChanged: (v) => refresh(() => mode = v!), title: const Text('درخواست فوری با موقعیت مکانی')),
              FilledButton.icon(onPressed: title.text.trim().length >= 4 && selectedCategory != null ? () => Navigator.pop(sheetContext, true) : null,
                icon: const Icon(Icons.send), label: const Text('ثبت درخواست')),
            ])),
          ))));
    if (ok == true && selectedCategory != null) {
      if (!widget.signedIn) {
        final loggedIn = await widget.onRequireAuth();
        if (!loggedIn) { title.dispose(); description.dispose(); return; }
      }
      try {
        Position? position;
        if (mode == 'immediate') {
          if (!await Geolocator.isLocationServiceEnabled()) throw ApiException('برای درخواست فوری، مکان‌یابی گوشی را روشن کن.');
          var permission = await Geolocator.checkPermission();
          if (permission == LocationPermission.denied) permission = await Geolocator.requestPermission();
          if (permission == LocationPermission.denied || permission == LocationPermission.deniedForever) {
            throw ApiException('برای اعزام متخصص نزدیک، مجوز موقعیت مکانی لازم است.');
          }
          position = await Geolocator.getCurrentPosition();
        }
        final createdOrder = await widget.api.createOrder(categoryId: selectedCategory!, title: title.text.trim(),
          description: description.text, requestMode: mode,
          latitude: position?.latitude, longitude: position?.longitude);
        if (mode == 'immediate' && createdOrder['id'] != null) await _showNearbyProviders(createdOrder['id'].toString());
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('درخواست آزاد ثبت شد؛ پیشنهادها را در درخواست‌های من پیگیری کن.')));
          setState(() => tab = 1);
          await _load();
        }
      } on ApiException catch (e) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      } catch (_) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('ثبت درخواست انجام نشد؛ اتصال اینترنت را بررسی کن.')));
      }
    }
    title.dispose(); description.dispose();
  }

  Future<void> _createOrder(Map<String, dynamic> service) async {
    final cat = service['category_id']?.toString();
    if (cat == null) return;
    final title = TextEditingController(text: 'درخواست ${service["title"] ?? "خدمت"}');
    final description = TextEditingController();
    DateTime? scheduledAt;
    String requestMode = "marketplace";
    final providerId = service["provider_id"]?.toString();
    final ok = await showModalBottomSheet<bool>(
      context: context, isScrollControlled: true,
      builder: (sheetContext) => StatefulBuilder(
        builder: (context, refreshSheet) => Padding(
          padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(context).viewInsets.bottom + 24),
          child: Directionality(textDirection: TextDirection.rtl,
            child: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text('ثبت درخواست خدمت', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 6),
              Text(service['title']?.toString() ?? 'خدمت انتخاب‌شده',
                style: TextStyle(color: Theme.of(context).colorScheme.primary, fontWeight: FontWeight.w700)),
              const SizedBox(height: 12),
              const Text('روش دریافت خدمت', style: TextStyle(fontWeight: FontWeight.w800)),
              RadioListTile<String>(contentPadding: EdgeInsets.zero, value: 'immediate', groupValue: requestMode,
                onChanged: (v) => refreshSheet(() { requestMode = v!; scheduledAt = null; }),
                title: const Text('فوری و اعزام متخصص نزدیک'), subtitle: const Text('برای متخصصان آنلاین ارسال می‌شود.')),
              RadioListTile<String>(contentPadding: EdgeInsets.zero, value: 'marketplace', groupValue: requestMode,
                onChanged: (v) => refreshSheet(() { requestMode = v!; }),
                title: const Text('دریافت پیشنهاد از متخصصان'), subtitle: const Text('پیشنهادها را مقایسه می‌کنی.')),
              if (providerId != null && providerId.length == 36)
                RadioListTile<String>(contentPadding: EdgeInsets.zero, value: 'selected', groupValue: requestMode,
                  onChanged: (v) => refreshSheet(() { requestMode = v!; scheduledAt = null; }),
                  title: const Text('فقط همین متخصص'), subtitle: const Text('درخواست مستقیماً برای همین متخصص می‌رود.')),
              if (providerId != null && providerId.length == 36)
                RadioListTile<String>(contentPadding: EdgeInsets.zero, value: 'scheduled', groupValue: requestMode,
                  onChanged: (v) => refreshSheet(() { requestMode = v!; }),
                  title: const Text('رزرو همین متخصص برای زمان مشخص'), subtitle: const Text('روز و ساعت مراجعه را تعیین کن.')),
              const SizedBox(height: 8),
              TextField(controller: title, maxLength: 180,
                decoration: const InputDecoration(labelText: 'عنوان درخواست', prefixIcon: Icon(Icons.edit_outlined))),
              const SizedBox(height: 8),
              TextField(controller: description, maxLines: 4, maxLength: 10000,
                decoration: const InputDecoration(labelText: 'شرح مشکل و جزئیات کار',
                  hintText: 'محل دقیق مشکل، ابعاد یا تعداد، شرایط دسترسی و موارد مهم را بنویسید.',
                  prefixIcon: Icon(Icons.notes_rounded), alignLabelWithHint: true)),
              const SizedBox(height: 12),
              if (requestMode == 'scheduled' || requestMode == 'marketplace') OutlinedButton.icon(
                onPressed: () async {
                  final now = DateTime.now();
                  final date = await showDatePicker(context: context, initialDate: scheduledAt ?? now,
                    firstDate: DateTime(now.year, now.month, now.day), lastDate: DateTime(now.year + 2),
                    helpText: 'انتخاب روز مراجعه');
                  if (date == null || !context.mounted) return;
                  final time = await showTimePicker(context: context,
                    initialTime: scheduledAt == null ? TimeOfDay.fromDateTime(now) : TimeOfDay.fromDateTime(scheduledAt!),
                    helpText: 'انتخاب ساعت مراجعه');
                  if (time == null) return;
                  refreshSheet(() => scheduledAt = DateTime(date.year, date.month, date.day, time.hour, time.minute));
                },
                icon: const Icon(Icons.calendar_month_outlined),
                label: Text(scheduledAt == null ? 'انتخاب زمان دلخواه (اختیاری)' :
                  'زمان مراجعه: ${MaterialLocalizations.of(context).formatMediumDate(scheduledAt!)}، ${TimeOfDay.fromDateTime(scheduledAt!).format(context)}')),
              if (scheduledAt != null)
                Align(alignment: Alignment.centerLeft, child: TextButton.icon(
                  onPressed: () => refreshSheet(() => scheduledAt = null),
                  icon: const Icon(Icons.close, size: 16), label: const Text('حذف زمان انتخاب‌شده'))),
              const SizedBox(height: 8),
              Container(padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(color: const Color(0xFFFFF4DF), borderRadius: BorderRadius.circular(14)),
                child: const Text('ثبت درخواست به معنی تأیید هزینه نهایی نیست. مبلغ قطعی یا پیشنهاد متخصص باید پیش از شروع کار به تأیید شما برسد.',
                  style: TextStyle(fontSize: 12, height: 1.5, color: Color(0xFF805817)))),
              const SizedBox(height: 14),
              FilledButton.icon(onPressed: title.text.trim().length < 4 ? null : () => Navigator.pop(sheetContext, true),
                icon: const Icon(Icons.send_rounded), label: const Text('ادامه و ثبت درخواست')),
            ])),
          ),
        ),
      ),
    );
    if (ok == true) {
      if (!widget.signedIn) {
        final loggedIn = await widget.onRequireAuth();
        if (!loggedIn) { title.dispose(); description.dispose(); return; }
      }
      try {
        if (requestMode == 'scheduled' && scheduledAt == null) {
          throw ApiException('برای رزرو زمان مشخص، روز و ساعت مراجعه را انتخاب کن.');
        }
        Position? requestPosition = currentPosition;
        if (requestMode == 'immediate') {
          if (!await Geolocator.isLocationServiceEnabled()) {
            throw ApiException('برای درخواست فوری، مکان‌یابی گوشی را روشن کن.');
          }
          var permission = await Geolocator.checkPermission();
          if (permission == LocationPermission.denied) permission = await Geolocator.requestPermission();
          if (permission == LocationPermission.denied || permission == LocationPermission.deniedForever) {
            throw ApiException('برای اعزام متخصص نزدیک، مجوز موقعیت مکانی لازم است.');
          }
          requestPosition = await Geolocator.getCurrentPosition();
        }
        final createdOrder = await widget.api.createOrder(categoryId: cat, serviceId: service['id']?.toString(),
          title: title.text.trim(), description: description.text, scheduledAt: scheduledAt,
          requestMode: requestMode,
          targetProviderId: (requestMode == 'selected' || requestMode == 'scheduled') ? providerId : null,
          latitude: requestPosition?.latitude, longitude: requestPosition?.longitude);
        if (requestMode == 'immediate' && createdOrder['id'] != null) await _showNearbyProviders(createdOrder['id'].toString());
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('درخواست شما ثبت شد. وضعیت آن را در بخش درخواست‌های من پیگیری کنید.')));
          setState(() => tab = 1); await _load();
        }
      } on ApiException catch (e) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      } catch (_) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('ثبت درخواست انجام نشد؛ اتصال اینترنت را بررسی کنید.')));
      }
    }
    title.dispose(); description.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final pages = [_catalog(), _orders(), _wallet(), _profile()];
    return Scaffold(
      appBar: AppBar(title: const Text('فرصت', style: TextStyle(fontWeight: FontWeight.bold)),
        actions: [if (!widget.signedIn) TextButton(onPressed: widget.onSignUp, child: const Text('ثبت‌نام')), IconButton(onPressed: _load, icon: const Icon(Icons.refresh))]),
      body: loading ? const Center(child: CircularProgressIndicator())
        : error != null ? Center(child: Padding(padding: const EdgeInsets.all(24),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              const Icon(Icons.cloud_off, size: 44), const SizedBox(height: 12), Text(error!, textAlign: TextAlign.center),
              const SizedBox(height: 12), FilledButton(onPressed: _load, child: const Text('تلاش مجدد')),
            ])))
        : IndexedStack(index: tab, children: pages),
      bottomNavigationBar: NavigationBar(selectedIndex: tab,
        onDestinationSelected: (value) => setState(() => tab = value),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.search), label: 'خدمات'),
          NavigationDestination(icon: Icon(Icons.assignment_outlined), label: 'درخواست‌های من'),
          NavigationDestination(icon: Icon(Icons.account_balance_wallet_outlined), label: 'کیف پول'),
          NavigationDestination(icon: Icon(Icons.person_outline), label: 'حساب من'),
        ]),
    );
  }

  Widget _catalog() => RefreshIndicator(
    onRefresh: _load,
    child: ListView(
      padding: const EdgeInsets.fromLTRB(18, 8, 18, 28),
      children: [
        Container(
          padding: const EdgeInsets.all(22),
          decoration: BoxDecoration(
            gradient: const LinearGradient(
              colors: [Color(0xFF075E54), Color(0xFF119B83), Color(0xFF45B99A)],
              begin: Alignment.topRight, end: Alignment.bottomLeft,
            ),
            borderRadius: BorderRadius.circular(28),
            boxShadow: [BoxShadow(color: const Color(0xFF087F72).withOpacity(.18),
              blurRadius: 24, offset: const Offset(0, 12))],
          ),
          child: Stack(children: [
            Positioned(left: -12, top: -18, child: Icon(Icons.auto_awesome,
              size: 112, color: Colors.white.withOpacity(.08))),
            Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Row(children: [
                Container(width: 38, height: 38,
                  decoration: BoxDecoration(color: Colors.white.withOpacity(.18),
                    borderRadius: BorderRadius.circular(13)),
                  child: const Icon(Icons.bolt_rounded, color: Colors.white)),
                const SizedBox(width: 10),
                const Text('فرصت؛ کارِ درست، آدمِ درست',
                  style: TextStyle(color: Colors.white, fontWeight: FontWeight.w700)),
              ]),
              const SizedBox(height: 22),
              const Text('چه کاری برات انجام بدیم؟',
                style: TextStyle(color: Colors.white, fontSize: 24, fontWeight: FontWeight.w900)),
              const SizedBox(height: 7),
              Text('خدمات موردنیازت رو پیدا کن و با خیال راحت سفارش بده.',
                style: TextStyle(color: Colors.white.withOpacity(.88), height: 1.6)),
              const SizedBox(height: 18),
              TextField(
                textInputAction: TextInputAction.search,
                onSubmitted: (value) async { search = value; await _load(); },
                decoration: InputDecoration(
                  hintText: 'مثلاً تعمیر کولر، نظافت منزل...',
                  prefixIcon: const Icon(Icons.search_rounded, color: Color(0xFF087F72)),
                  suffixIcon: IconButton(icon: const Icon(Icons.tune_rounded),
                    onPressed: () => _showSearchHint()),
                  filled: true, fillColor: Colors.white,
                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(17), borderSide: BorderSide.none),
                ),
              ),
            ]),
          ]),
        ),
        const SizedBox(height: 14),
        Row(children: [
          Expanded(child: OutlinedButton.icon(onPressed: locating ? null : _locateAndFindNearby,
            icon: locating ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.my_location),
            label: Text(locating ? 'در حال مکان‌یابی...' : 'متخصصان نزدیک من'))),
          const SizedBox(width: 8),
          Expanded(child: FilledButton.tonalIcon(onPressed: _openSmartAssistant, icon: const Icon(Icons.auto_awesome), label: const Text('دستیار هوشمند'))),
        ]),
        if (currentPosition != null) ...[
          const SizedBox(height: 6),
          Text('موقعیت ثبت شد: ${currentPosition!.latitude.toStringAsFixed(3)}, ${currentPosition!.longitude.toStringAsFixed(3)}', style: const TextStyle(fontSize: 11, color: Colors.black54)),
          ...nearbyServices.take(5).map((item) => ListTile(dense: true, contentPadding: EdgeInsets.zero, leading: const Icon(Icons.place_outlined), title: Text(item['title']?.toString() ?? 'خدمت'), subtitle: Text('${((item['distance_meters'] as num?)?.toDouble() ?? 0).round()} متر فاصله'))),
        ],
        const SizedBox(height: 22),
        Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Text('دسته‌بندی خدمات', style: Theme.of(context).textTheme.titleLarge?.copyWith(
            fontWeight: FontWeight.w900, color: const Color(0xFF173B36))),
          TextButton(onPressed: () { setState(() => categoryId = null); _load(); },
            child: const Text('مشاهده همه')),
        ]),
        const SizedBox(height: 10),
        if (visibleCategories.isEmpty && categoryId != null)
          const Text('زیرشاخه‌ای برای این دسته ثبت نشده است؛ خدمات این دسته را پایین‌تر ببینید.', style: TextStyle(color: Colors.black54))
        else if (visibleCategories.isEmpty)
          const Text('دسته‌بندی‌ها پس از دریافت از سرور نمایش داده می‌شوند.',
            style: TextStyle(color: Colors.black54))
        else
          GridView.builder(
            shrinkWrap: true, physics: const NeverScrollableScrollPhysics(),
            itemCount: visibleCategories.length > 12 ? 12 : visibleCategories.length,
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 4, mainAxisSpacing: 12, crossAxisSpacing: 10, childAspectRatio: .92),
            itemBuilder: (context, index) {
              final item = Map<String, dynamic>.from(visibleCategories[index] as Map);
              final id = item['id'].toString();
              final colors = const [Color(0xFFE4F5EF), Color(0xFFFFF0DC), Color(0xFFEAEAFF),
                Color(0xFFFFE9E8), Color(0xFFE3F1FF), Color(0xFFF5E9FF), Color(0xFFE9F5D9), Color(0xFFFFF0F5)];
              final icons = const [Icons.home_repair_service_rounded, Icons.cleaning_services_rounded,
                Icons.electrical_services_rounded, Icons.plumbing_rounded, Icons.local_shipping_rounded,
                Icons.computer_rounded, Icons.spa_rounded, Icons.more_horiz_rounded];
              return InkWell(
                borderRadius: BorderRadius.circular(19),
                onTap: () async { setState(() => categoryId = id); await _load(); },
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 10),
                  decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(19),
                    border: Border.all(color: const Color(0xFFE8EFEC))),
                  child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                    Container(width: 42, height: 42,
                      decoration: BoxDecoration(color: colors[index % colors.length], borderRadius: BorderRadius.circular(15)),
                      child: Icon(icons[index % icons.length], color: const Color(0xFF176B5B), size: 23)),
                    const SizedBox(height: 7),
                    Text(item['title']?.toString() ?? 'خدمات', maxLines: 2,
                      overflow: TextOverflow.ellipsis, textAlign: TextAlign.center,
                      style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                  ]),
                ),
              );
            },
          ),
        const SizedBox(height: 22),
        Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Text(categoryId == null ? 'خدمات پیشنهادی' : 'خدمات این دسته',
            style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w900,
              color: const Color(0xFF173B36))),
          if (categoryId != null) TextButton(onPressed: () async {
            setState(() => categoryId = null); await _load();
          }, child: const Text('پاک‌کردن فیلتر')),
        ]),
        const SizedBox(height: 10),
        if (services.isEmpty)
          Container(padding: const EdgeInsets.all(24),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(20)),
            child: Column(children: [
              const Icon(Icons.search_off_rounded, size: 38, color: Color(0xFF8BA29B)),
              const SizedBox(height: 8),
              const Text('فعلاً خدمت آماده‌ای برای نمایش وجود ندارد.'),
              const SizedBox(height: 10),
              const Text('می‌توانی درخواست آزاد ثبت کنی تا متخصصان برایت پیشنهاد بفرستند.', textAlign: TextAlign.center, style: TextStyle(color: Colors.black54)),
              const SizedBox(height: 12),
              FilledButton.icon(onPressed: _createGeneralOrder, icon: const Icon(Icons.add_task), label: const Text('ثبت درخواست آزاد')),
            ]))
        else
          ...services.map((item) {
            final service = Map<String, dynamic>.from(item as Map);
            final rawPrice = service['base_price_rial'];
            final price = rawPrice == null ? 'پس از بررسی' :
              '${(int.tryParse(rawPrice.toString()) ?? 0) ~/ 10} تومان';
            final mode = service['pricing_mode']?.toString() ?? 'quote';
            final fixed = mode == 'fixed';
            final modeLabel = {'fixed':'قیمت ثابت','hourly':'ساعتی','project':'پروژه‌ای','quote':'توافقی'}[mode] ?? 'توافقی';
            return Container(
              margin: const EdgeInsets.only(bottom: 12),
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(22),
                border: Border.all(color: const Color(0xFFE7EEEB))),
              child: Padding(padding: const EdgeInsets.all(15),
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  Row(children: [
                    Container(width: 54, height: 54,
                      decoration: BoxDecoration(
                        gradient: const LinearGradient(colors: [Color(0xFFDDF4EC), Color(0xFFE8F0FF)]),
                        borderRadius: BorderRadius.circular(17)),
                      child: const Icon(Icons.home_repair_service_rounded, color: Color(0xFF087F72), size: 27)),
                    const SizedBox(width: 12),
                    Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(service['title']?.toString() ?? 'خدمت',
                        style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 15)),
                      const SizedBox(height: 5),
                      Row(children: [
                        Icon(Icons.verified_user_outlined, size: 14, color: Colors.teal.shade600),
                        const SizedBox(width: 4),
                        Text('${service['provider']?.toString() ?? 'متخصص فرصت'}  ·  ★ ${service['rating'] ?? '۴٫۸'}  ·  ${service['reviews'] ?? 'نمونه'} نظر',
                          style: TextStyle(fontSize: 11, color: Colors.blueGrey.shade500)),
                      ]),
                    ])),
                    Container(padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
                      decoration: BoxDecoration(color: fixed ? const Color(0xFFE5F6EF) : const Color(0xFFFFF2DF),
                        borderRadius: BorderRadius.circular(12)),
                      child: Text(modeLabel,
                        style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800,
                          color: fixed ? const Color(0xFF087F72) : const Color(0xFF9A641D)))),
                  ]),
                  if ((service['description'] ?? '').toString().isNotEmpty) ...[
                    const SizedBox(height: 12),
                    Text(service['description'].toString(), maxLines: 2,
                      overflow: TextOverflow.ellipsis, style: TextStyle(color: Colors.blueGrey.shade600, height: 1.45)),
                  ],
                  if (service['provider_id'] != null && service['provider_id'].toString().length == 36) ...[
                    Align(alignment: Alignment.centerRight, child: TextButton.icon(
                      onPressed: () => Navigator.push(context, MaterialPageRoute(
                        builder: (_) => ProviderInquiryScreen(api: widget.api, providerId: service['provider_id'].toString()),
                      )),
                      icon: const Icon(Icons.fact_check_outlined, size: 18),
                      label: const Text('استعلام کامل متخصص'),
                    )),
                  ],
                  const SizedBox(height: 14),
                  Row(children: [
                    const Icon(Icons.payments_outlined, size: 17, color: Color(0xFF087F72)),
                    const SizedBox(width: 6),
                    const Text('هزینه: ', style: TextStyle(color: Colors.black54, fontSize: 12)),
                    Expanded(child: Text(price, style: const TextStyle(fontWeight: FontWeight.w900,
                      color: Color(0xFF087F72), fontSize: 13))),
                    FilledButton.icon(
                      style: FilledButton.styleFrom(
                        backgroundColor: const Color(0xFF087F72), foregroundColor: Colors.white,
                        padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 11),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14))),
                      onPressed: () => _createOrder(service),
                      icon: const Icon(Icons.arrow_back_rounded, size: 17),
                      label: const Text('ثبت درخواست'),
                    ),
                  ]),
                ]),
              ),
            );
          }),
        const SizedBox(height: 8),
        if (widget.signedIn)
          FutureBuilder<Map<String, dynamic>>(
            future: loyaltyFuture ??= widget.api.loyalty(),
            builder: (context, snapshot) {
              final data = snapshot.data ?? const <String, dynamic>{};
              final tier = {'bronze':'برنزی','silver':'نقره‌ای','gold':'طلایی','platinum':'پلاتینیوم'}[data['tier']] ?? 'برنزی';
              return Container(padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(color: const Color(0xFFFFF3D9), borderRadius: BorderRadius.circular(20)),
                child: Row(children: [
                  const Icon(Icons.emoji_events_outlined, color: Color(0xFFB87916), size: 28),
                  const SizedBox(width: 12),
                  Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    const Text('باشگاه مشتریان فرصت', style: TextStyle(fontWeight: FontWeight.w900, color: Color(0xFF81530E))),
                    Text(snapshot.connectionState == ConnectionState.waiting ? 'در حال دریافت امتیازهای واقعی شما...' :
                      'امتیاز قابل استفاده: ' + (data['points_balance'] ?? 0).toString() + ' · سطح عضویت: ' + tier,
                      style: const TextStyle(fontSize: 12, color: Color(0xFF81530E))),
                    Text('مجموع امتیازهای کسب‌شده: ' + (data['lifetime_points'] ?? 0).toString(),
                      style: const TextStyle(fontSize: 11, color: Color(0xFF81530E))),
                  ])),
                  TextButton(
                    onPressed: ((data['points_balance'] as num?)?.toInt() ?? 0) < 500 ? null : () async {
                      try {
                        final voucher = await widget.api.redeemLoyalty();
                        if (!mounted) return;
                        setState(() { loyaltyFuture = widget.api.loyalty(); });
                        await showDialog<void>(context: context, builder: (context) => AlertDialog(
                          title: const Text('کد تخفیف باشگاه شما'),
                          content: SelectableText('کد: ' + voucher['code'].toString() + '\nتخفیف: ۵۰٬۰۰۰ تومان\nاعتبار: ۳۰ روز'),
                          actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('بستن'))],
                        ));
                      } on ApiException catch (e) {
                        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
                      }
                    },
                    child: const Text('تبدیل ۵۰۰ امتیاز'),
                  ),
                  IconButton(onPressed: () => setState(() { loyaltyFuture = widget.api.loyalty(); }),
                    icon: const Icon(Icons.refresh, color: Color(0xFF81530E))),
                ]));
            },
          ),
        const SizedBox(height: 10),
        Container(padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(color: const Color(0xFFE8F3FF), borderRadius: BorderRadius.circular(20)),
          child: const Row(children: [
            Icon(Icons.shield_moon_outlined, color: Color(0xFF356B9A), size: 27),
            SizedBox(width: 12),
            Expanded(child: Text('قیمت و شرایط سفارش پیش از نهایی‌کردن به شما نمایش داده می‌شود.',
              style: TextStyle(color: Color(0xFF315C7C), height: 1.5, fontWeight: FontWeight.w600))),
          ])),
      ],
    ),
  );

  void _showSearchHint() {
    showModalBottomSheet<void>(context: context, builder: (context) => Directionality(
      textDirection: TextDirection.rtl,
      child: SafeArea(child: Padding(padding: const EdgeInsets.all(22),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const Text('جست‌وجوی خدمات', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          const Text('نام خدمت یا تخصص موردنیازت را بنویس و دکمه جست‌وجو را بزن.'),
          const SizedBox(height: 12),
          FilledButton(onPressed: () => Navigator.pop(context), child: const Text('متوجه شدم')),
        ]),
      )),
    ));
  }


  Future<void> _reviewOrder(Map<String, dynamic> order) async {
    final comment = TextEditingController();
    int rating = 5;
    final result = await showDialog<Map<String, dynamic>>(context: context,
      builder: (context) => StatefulBuilder(builder: (context, setDialogState) => AlertDialog(
        title: const Text('ثبت تجربه و امتیاز متخصص'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          DropdownButtonFormField<int>(
            value: rating, decoration: const InputDecoration(labelText: 'امتیاز شما'),
            items: [5,4,3,2,1].map((v) => DropdownMenuItem(value: v, child: Text('$v از ۵ ستاره'))).toList(),
            onChanged: (v) { if (v != null) setDialogState(() => rating = v); },
          ),
          const SizedBox(height: 12),
          TextField(controller: comment, minLines: 3, maxLines: 5,
            decoration: const InputDecoration(labelText: 'توضیح تجربه شما', hintText: 'کیفیت کار، خوش‌قولی و رفتار متخصص...')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('انصراف')),
          FilledButton(onPressed: () {
            if (comment.text.trim().length >= 3) Navigator.pop(context, {'rating': rating, 'comment': comment.text.trim()});
          }, child: const Text('ثبت نظر')),
        ],
      )));
    comment.dispose();
    if (result == null) return;
    try {
      await widget.api.createProviderReview(orderId: order['id'].toString(),
        rating: result['rating'] as int, comment: result['comment'] as String);
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('نظر شما با موفقیت ثبت شد.')));
      await _load();
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('ثبت نظر انجام نشد. دوباره تلاش کنید.')));
    }
  }

  Future<void> _viewOrderQuotes(Map<String, dynamic> order) async {
    try {
      final quotes = await widget.api.orderQuotes(order['id'].toString());
      if (!mounted) return;
      await showModalBottomSheet<void>(context: context, isScrollControlled: true,
        builder: (context) => Directionality(textDirection: TextDirection.rtl,
          child: SafeArea(child: Padding(padding: const EdgeInsets.all(18),
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text('پیشنهادهای متخصصان', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 10),
              if (quotes.isEmpty) const Padding(padding: EdgeInsets.all(24), child: Text('هنوز پیشنهادی برای این درخواست ثبت نشده است.')),
              ...quotes.map((raw) {
                final quote = Map<String, dynamic>.from(raw as Map);
                final priceRial = (quote['price_rial'] as num?)?.toInt() ?? 0;
                return Card(margin: const EdgeInsets.only(bottom: 8), child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    Text('${(priceRial ~/ 10).toString()} تومان', style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 17)),
                    if ((quote['message'] ?? '').toString().isNotEmpty) Text(quote['message'].toString()),
                    const SizedBox(height: 8),
                    FilledButton(onPressed: quote['status'] != 'pending' ? null : () async {
                      try {
                        await widget.api.acceptOrderQuote(order['id'].toString(), quote['id'].toString());
                        if (mounted) Navigator.pop(context);
                        await _load();
                        if (mounted) ScaffoldMessenger.of(this.context).showSnackBar(const SnackBar(content: Text('پیشنهاد انتخاب شد؛ قیمت مورد توافق ثبت شد.')));
                      } on ApiException catch (e) {
                        if (mounted) ScaffoldMessenger.of(this.context).showSnackBar(SnackBar(content: Text(e.message)));
                      }
                    }, child: const Text('انتخاب این متخصص و تأیید قیمت')),
                  ]),
                ));
              }),
            ]),
          )),
        ));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }



  Future<void> _refundOrder(Map<String, dynamic> order) async {
    final confirmed = await showDialog<bool>(context: context, builder: (context) => Directionality(
      textDirection: TextDirection.rtl,
      child: AlertDialog(
        title: const Text('بازپرداخت آزمایشی'),
        content: const Text('اگر خدمت هنوز شروع نشده باشد، وجه آزمایشی به کیف پول مشتری برمی‌گردد و سفارش لغو می‌شود. ادامه می‌دهی؟'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('انصراف')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('تأیید بازپرداخت')),
        ],
      ),
    ));
    if (confirmed != true) return;
    try {
      final payment = await widget.api.orderPayment(order['id'].toString());
      final result = await widget.api.refundSandboxPayment(payment['id'].toString());
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(
        result['status'] == 'refunded' ? 'بازپرداخت آزمایشی انجام شد و سفارش لغو شد.' : 'وضعیت بازپرداخت: '+result['status'].toString(),
      )));
      await _load();
      setState(() { walletFuture = widget.api.wallet(); });
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Future<void> _payOrder(Map<String, dynamic> order) async {
    final coupon = TextEditingController();
    final choice = await showModalBottomSheet<Map<String, String>>(context: context, isScrollControlled: true, builder: (context) => Directionality(
      textDirection: TextDirection.rtl,
      child: SafeArea(child: Padding(padding: EdgeInsets.fromLTRB(18,18,18,MediaQuery.of(context).viewInsets.bottom+18), child: Column(
        mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const Text('درگاه پرداخت آزمایشی', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
          const SizedBox(height: 8),
          const Text('هیچ پول واقعی جابه‌جا نمی‌شود. نتیجهٔ تراکنش را برای آزمون انتخاب کن.'),
          const SizedBox(height: 12),
          TextField(controller: coupon, textCapitalization: TextCapitalization.characters,
            decoration: const InputDecoration(labelText: 'کد تخفیف (اختیاری)', prefixIcon: Icon(Icons.local_offer_outlined))),
          const SizedBox(height: 12),
          FilledButton.icon(onPressed: () => Navigator.pop(context, {'choice':'card_success','coupon':coupon.text.trim()}), icon: const Icon(Icons.credit_card), label: const Text('پرداخت کارت آزمایشی · موفق')),
          OutlinedButton.icon(onPressed: () => Navigator.pop(context, {'choice':'card_failure','coupon':coupon.text.trim()}), icon: const Icon(Icons.error_outline), label: const Text('شبیه‌سازی پرداخت ناموفق')),
          OutlinedButton.icon(onPressed: () => Navigator.pop(context, {'choice':'wallet_success','coupon':coupon.text.trim()}), icon: const Icon(Icons.account_balance_wallet), label: const Text('پرداخت از کیف پول')),
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('انصراف')),
        ],
      ))),
    ));
    coupon.dispose();
    if (choice == null) return;
    try {
      final method = choice['choice']!.startsWith('wallet') ? 'wallet' : 'sandbox_card';
      final intent = await widget.api.createSandboxPayment(
        orderId: order['id'].toString(), method: method,
        idempotencyKey: 'checkout-'+DateTime.now().microsecondsSinceEpoch.toString(),
        couponCode: choice['coupon'],
      );
      final result = await widget.api.confirmSandboxPayment(
        intent['id'].toString(), outcome: choice['choice']!.endsWith('failure') ? 'failure' : 'success',
      );
      if (!mounted) return;
      final discount = (intent['discount_rial'] as num?)?.toInt() ?? 0;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(
        result['status'] == 'succeeded'
          ? 'پرداخت آزمایشی موفق بود؛ وجه در حساب امانی قرار گرفت.' + (discount > 0 ? ' تخفیف اعمال‌شده: ' + _toman(discount) : '')
          : result['status'] == 'failed' ? 'تراکنش ناموفق آزمایشی ثبت شد.' : 'وضعیت پرداخت: '+result['status'].toString(),
      )));
      await _load();
      setState(() { walletFuture = widget.api.wallet(); });
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Future<void> _topUpSandboxWallet() async {
    final amount = TextEditingController(text: '100000');
    final toman = await showDialog<int>(context: context, builder: (context) => Directionality(
      textDirection: TextDirection.rtl,
      child: AlertDialog(
        title: const Text('شارژ آزمایشی کیف پول'),
        content: TextField(controller: amount, keyboardType: TextInputType.number,
          decoration: const InputDecoration(labelText: 'مبلغ به تومان')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('انصراف')),
          FilledButton(onPressed: () { final value = int.tryParse(amount.text.trim()); if (value != null && value >= 1000) Navigator.pop(context, value); },
            child: const Text('شارژ آزمایشی')),
        ],
      ),
    ));
    amount.dispose();
    if (toman == null) return;
    try {
      await widget.api.sandboxTopUp(amountRial: toman * 10,
        idempotencyKey: 'mobile-topup-'+DateTime.now().microsecondsSinceEpoch.toString());
      if (mounted) setState(() { walletFuture = widget.api.wallet(); });
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  String _toman(dynamic value) => '${((value as num?)?.toInt() ?? 0) ~/ 10} تومان';

  Widget _wallet() {
    if (!widget.signedIn) return Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
      const Icon(Icons.lock_outline, size: 40), const SizedBox(height: 10),
      const Text('برای مشاهده کیف پول وارد حساب شو.'),
      const SizedBox(height: 10), FilledButton(onPressed: widget.onRequireAuth, child: const Text('ورود')),
    ]));
    walletFuture ??= widget.api.wallet();
    return FutureBuilder<Map<String, dynamic>>(future: walletFuture, builder: (context, snapshot) {
      if (snapshot.connectionState == ConnectionState.waiting) return const Center(child: CircularProgressIndicator());
      if (snapshot.hasError) return Center(child: TextButton(onPressed: () => setState(() { walletFuture = widget.api.wallet(); }), child: const Text('دریافت کیف پول ناموفق بود؛ تلاش دوباره')));
      final data = snapshot.data ?? {};
      final transactions = (data['transactions'] as List? ?? []).cast<Map>();
      return RefreshIndicator(onRefresh: () async { setState(() { walletFuture = widget.api.wallet(); }); },
        child: ListView(padding: const EdgeInsets.all(18), children: [
          Card(child: Padding(padding: const EdgeInsets.all(22), child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            const Text('موجودی قابل استفاده', style: TextStyle(color: Colors.black54)),
            const SizedBox(height: 8),
            Text(_toman(data['available_balance_rial']),
              style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w900, color: Color(0xFF087F72))),
            const SizedBox(height: 6),
            Text('مبلغ امانی: '+_toman(data['held_balance_rial'])),
            const SizedBox(height: 14),
            FilledButton.icon(onPressed: _topUpSandboxWallet, icon: const Icon(Icons.add_card), label: const Text('شارژ آزمایشی کیف پول')),
            const Text('محیط آزمایشی؛ این موجودی ارزش نقدی ندارد و قابل برداشت نیست.', style: TextStyle(fontSize: 11, color: Colors.black54)),
          ]))),
          const SizedBox(height: 16),
          const Text('تراکنش‌ها', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
          const SizedBox(height: 8),
          if (transactions.isEmpty) const Padding(padding: EdgeInsets.all(24), child: Center(child: Text('هنوز تراکنشی ثبت نشده است.'))),
          ...transactions.map((tx) => Card(margin: const EdgeInsets.only(bottom: 8), child: ListTile(
            leading: const CircleAvatar(child: Icon(Icons.receipt_long_outlined)),
            title: Text(tx['description']?.toString() ?? 'تراکنش کیف پول'),
            subtitle: Text(tx['type']?.toString() ?? ''),
            trailing: Text(_toman(tx['amount_rial'])),
          ))),
        ]));
    });
  }

  Future<void> _cancelCustomerOrder(Map<String, dynamic> order) async {
    final confirmed = await showDialog<bool>(context: context, builder: (context) => Directionality(
      textDirection: TextDirection.rtl,
      child: AlertDialog(
        title: const Text('لغو درخواست'),
        content: const Text('درخواست لغو شود؟ اگر متخصصی آن را پذیرفته باشد نیز از تخصیص خارج خواهد شد.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('بازگشت')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('لغو درخواست')),
        ],
      ),
    ));
    if (confirmed != true) return;
    try {
      await widget.api.cancelOrder(order['id'].toString());
      await _load();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('درخواست لغو شد.')));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Widget _orders() => !widget.signedIn ? Center(child: Column(mainAxisSize: MainAxisSize.min, children: [const Icon(Icons.lock_outline, size: 42), const SizedBox(height: 12), const Text('برای مشاهده درخواست‌ها وارد حساب شو.'), const SizedBox(height: 12), FilledButton(onPressed: widget.onRequireAuth, child: const Text('ورود به حساب'))])) : RefreshIndicator(onRefresh: _load,
    child: orders.isEmpty
      ? ListView(children: const [SizedBox(height: 140), Center(child: Text('هنوز درخواستی ثبت نکرده‌ای.'))])
      : ListView(padding: const EdgeInsets.all(16), children: orders.map((item) {
          final order = Map<String, dynamic>.from(item as Map);
          final orderStatus = order['status'] == 'open' && order['assigned_provider_id'] != null
              ? 'متخصص درخواست را پذیرفته؛ منتظر پیشنهاد قیمت نهایی'
              : 'وضعیت: ${_status(order["status"]?.toString())}';
          return Card(child: Padding(padding: const EdgeInsets.symmetric(vertical: 6),
            child: Column(children: [
              ListTile(leading: const CircleAvatar(child: Icon(Icons.assignment_outlined)),
                title: Text(order['title']?.toString() ?? 'درخواست'),
                subtitle: Text(orderStatus)),
              if (order['assigned_provider'] is Map) Builder(builder: (context) {
                final provider = Map<String, dynamic>.from(order['assigned_provider'] as Map);
                final name = provider['display_name']?.toString() ?? 'متخصص فرصت';
                return ListTile(
                  leading: CircleAvatar(
                    backgroundImage: provider['avatar_url'] != null ? NetworkImage(widget.api.mediaUri(provider['avatar_url'].toString()).toString()) : null,
                    child: provider['avatar_url'] == null ? Text(name.isNotEmpty ? name.substring(0, 1) : 'م') : null,
                  ),
                  title: Text(name, style: const TextStyle(fontWeight: FontWeight.w800)),
                  subtitle: Text('${provider['headline'] ?? 'متخصص خدمات'} · کد متخصص: ${provider['code'] ?? '—'}'),
                  trailing: provider['is_verified'] == true ? const Icon(Icons.verified, color: Colors.teal) : null,
                );
              }),
              if (order['status'] == 'open' || order['status'] == 'quoted')
                Align(alignment: Alignment.centerRight, child: Padding(
                  padding: const EdgeInsets.only(right: 16, bottom: 8),
                  child: TextButton.icon(
                    onPressed: () => _cancelCustomerOrder(order),
                    icon: const Icon(Icons.cancel_outlined),
                    label: const Text('لغو درخواست'),
                  ),
                )),
              if (order['status'] == 'quoted')
                Align(alignment: Alignment.centerRight, child: Padding(
                  padding: const EdgeInsets.only(right: 16, bottom: 8),
                  child: FilledButton.tonalIcon(
                    onPressed: () => _viewOrderQuotes(order),
                    icon: const Icon(Icons.compare_arrows),
                    label: const Text('مقایسه پیشنهادها و انتخاب متخصص'),
                  ),
                )),
              if (order['status'] == 'accepted' && order['agreed_price_rial'] != null)
                Align(alignment: Alignment.centerRight, child: Padding(
                  padding: const EdgeInsets.only(right: 16, bottom: 8),
                  child: FilledButton.icon(
                    onPressed: () => _payOrder(order),
                    icon: const Icon(Icons.lock_outline),
                    label: Text('پرداخت آزمایشی · '+(((order['agreed_price_rial'] as num).toInt() / 10).round()).toString()+' تومان'),
                  ),
                )),
              if (order['status'] == 'accepted')
                Align(alignment: Alignment.centerRight, child: Padding(
                  padding: const EdgeInsets.only(right: 16, bottom: 8),
                  child: TextButton.icon(
                    onPressed: () => _refundOrder(order),
                    icon: const Icon(Icons.assignment_return_outlined),
                    label: const Text('بازپرداخت آزمایشی و لغو سفارش'),
                  ),
                )),
              if (order['status'] == 'accepted' || order['status'] == 'in_progress')
                Align(alignment: Alignment.centerRight, child: Padding(
                  padding: const EdgeInsets.only(right: 16, bottom: 8),
                  child: OutlinedButton.icon(
                    onPressed: () => _startOrderCall(order),
                    icon: const Icon(Icons.call_outlined),
                    label: const Text('تماس صوتی با متخصص'),
                  ),
                )),
              if (order['status'] == 'completed')
                Align(alignment: Alignment.centerRight, child: Padding(
                  padding: const EdgeInsets.only(right: 16, bottom: 8),
                  child: TextButton.icon(
                    onPressed: () => _reviewOrder(order),
                    icon: const Icon(Icons.star_outline), label: const Text('ثبت امتیاز و نظر متخصص'),
                  ),
                )),
            ]),
          ));
        }).toList()));

  Future<void> _submitProviderQuote(Map<String, dynamic> order) async {
    final price = TextEditingController();
    final message = TextEditingController();
    final ok = await showDialog<bool>(context: context, builder: (context) => Directionality(
      textDirection: TextDirection.rtl,
      child: AlertDialog(
        title: const Text('ارسال پیشنهاد قیمت'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: price, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'قیمت پیشنهادی به تومان')),
          const SizedBox(height: 8),
          TextField(controller: message, maxLines: 3, decoration: const InputDecoration(labelText: 'توضیح، زمان و شرایط اجرا')),
          const SizedBox(height: 8),
          const Text('قیمت پیشنهادی تا زمان تأیید مشتری قطعی نیست.', style: TextStyle(fontSize: 12)),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('انصراف')),
          FilledButton(onPressed: () => Navigator.pop(context, (int.tryParse(price.text.trim()) ?? 0) > 0), child: const Text('ارسال پیشنهاد')),
        ],
      ),
    ));
    if (ok == true) {
      try {
        await widget.api.submitOrderQuote(order['id'].toString(), priceRial: int.parse(price.text.trim()) * 10, message: message.text);
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('پیشنهاد قیمت برای مشتری ارسال شد.')));
      } on ApiException catch (e) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
    price.dispose(); message.dispose();
  }

  Future<void> _openIncomingRequests() async {
    try {
      final incoming = await widget.api.incomingProviderOrders();
      if (!mounted) return;
      await showModalBottomSheet<void>(
        context: context, isScrollControlled: true,
        builder: (sheetContext) => Directionality(
          textDirection: TextDirection.rtl,
          child: StatefulBuilder(builder: (context, refresh) => SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(18),
              child: SizedBox(
                height: MediaQuery.of(context).size.height * .68,
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  Text('درخواست‌های ورودی', style: Theme.of(context).textTheme.titleLarge),
                  const SizedBox(height: 8),
                  const Text('درخواست‌های فوری، سفارش‌های بازار و درخواست‌های اختصاصی شما.'),
                  const SizedBox(height: 12),
                  Expanded(child: incoming.isEmpty
                    ? const Center(child: Text('در حال حاضر درخواست فوری بازی وجود ندارد.'))
                    : ListView(children: incoming.map((raw) {
                        final order = Map<String, dynamic>.from(raw as Map);
                        return Card(margin: const EdgeInsets.only(bottom: 10), child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                            Text(order['title']?.toString() ?? 'درخواست خدمت', style: const TextStyle(fontWeight: FontWeight.w800)),
                            if ((order['description'] ?? '').toString().isNotEmpty) Text(order['description'].toString()),
                            if (order['location_latitude'] != null && order['location_longitude'] != null)
                              Text('موقعیت مشتری: ${order['location_latitude']}, ${order['location_longitude']}', style: const TextStyle(fontSize: 12, color: Colors.black54)),
                            const SizedBox(height: 8),
                            if (order['request_mode'] == 'immediate' && order['assigned_provider_id'] == null)
                              FilledButton.icon(
                                onPressed: () async {
                                  try {
                                    await widget.api.acceptImmediateOrder(order['id'].toString());
                                    incoming.removeWhere((x) => (x as Map)['id'].toString() == order['id'].toString());
                                    refresh(() {});
                                    if (mounted) ScaffoldMessenger.of(this.context).showSnackBar(const SnackBar(content: Text('درخواست به شما واگذار شد.')));
                                  } on ApiException catch (e) {
                                    if (mounted) ScaffoldMessenger.of(this.context).showSnackBar(SnackBar(content: Text(e.message)));
                                  }
                                },
                                icon: const Icon(Icons.check_circle_outline),
                                label: const Text('پذیرش فوری'),
                              )
                            else
                              FilledButton.icon(
                                onPressed: () => _submitProviderQuote(order),
                                icon: const Icon(Icons.send_outlined),
                                label: const Text('ارسال پیشنهاد قیمت'),
                              ),
                          ]),
                        ));
                      }).toList())),
                ]),
              ),
            ),
          )),
        ),
      );
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Future<void> _resumeProviderPresence() async {
    try {
      final profile = await widget.api.providerProfile();
      if (profile['is_accepting_orders'] == true && mounted) {
        await _refreshProviderPresence();
        _providerPresenceTimer?.cancel();
        _providerPresenceTimer = Timer.periodic(const Duration(minutes: 1), (_) => _refreshProviderPresence());
      }
    } catch (_) {}
  }

  Future<void> _refreshProviderPresence() async {
    if (!mounted || !widget.signedIn) return;
    try {
      final position = await Geolocator.getCurrentPosition();
      await widget.api.updateProviderLiveLocation(latitude: position.latitude,
        longitude: position.longitude, accuracyMeters: position.accuracy);
    } catch (_) {
      // The server expires presence automatically if a fresh, consented location cannot be sent.
    }
  }

  Future<void> _toggleProviderAvailability() async {
    try {
      final profile = await widget.api.providerProfile();
      final next = profile['is_accepting_orders'] != true;
      if (next) {
        if (!await Geolocator.isLocationServiceEnabled()) throw ApiException('برای نمایش در فهرست متخصصان نزدیک، مکان‌یابی گوشی را روشن کن.');
        var permission = await Geolocator.checkPermission();
        if (permission == LocationPermission.denied) permission = await Geolocator.requestPermission();
        if (permission == LocationPermission.denied || permission == LocationPermission.deniedForever) {
          throw ApiException('برای دریافت درخواست‌های نزدیک، اجازه اشتراک موقعیت مکانی لازم است. هر زمان بخواهی می‌توانی آفلاین شوی.');
        }
        final position = await Geolocator.getCurrentPosition();
        await widget.api.setProviderAvailability(true);
        await widget.api.updateProviderLiveLocation(latitude: position.latitude,
          longitude: position.longitude, accuracyMeters: position.accuracy);
        _providerPresenceTimer?.cancel();
        _providerPresenceTimer = Timer.periodic(const Duration(minutes: 1), (_) => _refreshProviderPresence());
      } else {
        _providerPresenceTimer?.cancel();
        _providerPresenceTimer = null;
        await widget.api.setProviderAvailability(false);
        await widget.api.stopProviderLiveLocation();
      }
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(next ? 'آنلاین شدید؛ موقعیت شما با رضایتتان هر یک دقیقه تازه می‌شود و فقط برای یافتن درخواست نزدیک استفاده می‌شود.' : 'آفلاین شدید؛ ارسال موقعیت و درخواست جدید متوقف شد.'),
      ));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.statusCode == 404 ? 'ابتدا پروفایل متخصص خود را ایجاد کن.' : e.message)));
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('تغییر وضعیت آنلاین انجام نشد؛ دسترسی مکان و اینترنت را بررسی کنید.')));
    }
  }

  Future<void> _openProviderPanel() async {
    try {
      await widget.api.providerProfile();
    } on ApiException catch (e) {
      if (e.statusCode == 404) {
        final headline = TextEditingController();
        final bio = TextEditingController();
        final created = await showModalBottomSheet<bool>(context: context, isScrollControlled: true,
          builder: (context) => Directionality(textDirection: TextDirection.rtl,
            child: Padding(padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(context).viewInsets.bottom + 24),
              child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Text('ساخت پروفایل متخصص', style: Theme.of(context).textTheme.titleLarge),
                const SizedBox(height: 12),
                TextField(controller: headline, decoration: const InputDecoration(labelText: 'عنوان تخصصی')),
                const SizedBox(height: 10),
                TextField(controller: bio, maxLines: 3, decoration: const InputDecoration(labelText: 'معرفی و سابقه')),
                const SizedBox(height: 14),
                FilledButton(onPressed: () => Navigator.pop(context, headline.text.trim().length >= 3),
                  child: const Text('ایجاد پروفایل')),
              ]),
            )));
        if (created == true) {
          try {
            await widget.api.createProviderProfile(headline: headline.text.trim(), bio: bio.text.trim());
          } on ApiException catch (createError) {
            if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(createError.message)));
            headline.dispose(); bio.dispose(); return;
          }
        }
        headline.dispose(); bio.dispose();
        if (created != true) return;
      } else {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
        return;
      }
    }
    if (!mounted) return;
    final title = TextEditingController();
    final description = TextEditingController();
    final price = TextEditingController();
    String? selectedCategory = categories.isEmpty ? null : (categories.first as Map)['id']?.toString();
    String pricingMode = 'quote';
    final saved = await showModalBottomSheet<bool>(context: context, isScrollControlled: true,
      builder: (context) => StatefulBuilder(builder: (context, setSheetState) =>
        Directionality(textDirection: TextDirection.rtl,
          child: Padding(padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(context).viewInsets.bottom + 24),
            child: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text('ثبت خدمت جدید', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(value: selectedCategory, decoration: const InputDecoration(labelText: 'دسته‌بندی'),
                items: categories.map((item) { final m = Map<String, dynamic>.from(item as Map); return DropdownMenuItem(value: m['id'].toString(), child: Text(m['title'].toString())); }).toList(),
                onChanged: (v) => setSheetState(() => selectedCategory = v)),
              const SizedBox(height: 10),
              TextField(controller: title, decoration: const InputDecoration(labelText: 'عنوان خدمت')),
              const SizedBox(height: 10),
              TextField(controller: description, maxLines: 3, decoration: const InputDecoration(labelText: 'شرح خدمت')),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(value: pricingMode, decoration: const InputDecoration(labelText: 'روش قیمت‌گذاری'),
                items: const [
                  DropdownMenuItem(value: 'quote', child: Text('توافقی')),
                  DropdownMenuItem(value: 'fixed', child: Text('قیمت ثابت')),
                  DropdownMenuItem(value: 'hourly', child: Text('ساعتی')),
                  DropdownMenuItem(value: 'project', child: Text('پروژه‌ای')),
                ], onChanged: (v) => setSheetState(() => pricingMode = v ?? 'quote')),
              if (pricingMode != 'quote') ...[
                const SizedBox(height: 10),
                TextField(controller: price, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'قیمت به تومان')),
              ],
              const SizedBox(height: 14),
              FilledButton(onPressed: () => Navigator.pop(context, selectedCategory != null && title.text.trim().length >= 3 &&
                (pricingMode == 'quote' || (int.tryParse(price.text.trim()) ?? 0) > 0)),
                child: const Text('ثبت خدمت')),
            ])),
          ))));
    if (saved == true) {
      try {
        await widget.api.createService(categoryId: selectedCategory!, title: title.text.trim(),
          description: description.text.trim(), pricingMode: pricingMode,
          basePriceRial: pricingMode == 'quote' ? null : (int.parse(price.text.trim()) * 10));
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('خدمت شما ثبت شد و پس از فعال بودن پروفایل نمایش داده می‌شود.')));
        await _load();
      } on ApiException catch (e) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
    title.dispose(); description.dispose(); price.dispose();
  }

  Future<void> _openSupportScreen() async {
    await Navigator.push(context, MaterialPageRoute(
      builder: (_) => SupportScreen(api: widget.api),
    ));
  }

  Future<void> _openServiceAreasPanel() async {
    try {
      await widget.api.providerProfile();
      if (!mounted) return;
      await Navigator.push(context, MaterialPageRoute(
        builder: (_) => ProviderServiceAreasScreen(api: widget.api),
      ));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(e.statusCode == 404 ? 'ابتدا پروفایل متخصص را ایجاد کنید.' : e.message),
      ));
    }
  }

  Future<void> _openPortfolioPanel() async {
    try {
      await widget.api.providerProfile();
      if (!mounted) return;
      await Navigator.push(context, MaterialPageRoute(builder: (_) => ProviderPortfolioScreen(api: widget.api)));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.statusCode == 404 ? 'ابتدا پروفایل متخصص را ایجاد کنید.' : e.message)));
    }
  }

  Widget _profile() => ListView(padding: const EdgeInsets.all(20), children: [
    const CircleAvatar(radius: 38, child: Icon(Icons.person, size: 38)),
    const SizedBox(height: 12),
    Center(child: Text(widget.signedIn ? 'حساب کاربری فرصت' : 'به فرصت خوش آمدی',
      style: Theme.of(context).textTheme.titleLarge)),
    const SizedBox(height: 8),
    Center(child: Text(widget.signedIn ? 'حساب شما فعال است.' : 'برای دیدن خدمات نیازی به ورود نیست.',
      style: const TextStyle(color: Colors.black54))),
    const SizedBox(height: 24),
    if (!widget.signedIn) ...[
      FilledButton.icon(onPressed: widget.onSignUp, icon: const Icon(Icons.person_add_alt_1), label: const Text('ثبت‌نام')),
      const SizedBox(height: 10),
      OutlinedButton.icon(onPressed: widget.onRequireAuth, icon: const Icon(Icons.login), label: const Text('ورود به حساب')),
    ] else ...[
      FilledButton.icon(onPressed: _openProviderPanel, icon: const Icon(Icons.storefront_outlined), label: const Text('پنل متخصص و ثبت خدمت')),
      const SizedBox(height: 10),
      OutlinedButton.icon(onPressed: _toggleProviderAvailability, icon: const Icon(Icons.wifi_tethering), label: const Text('تغییر وضعیت آنلاین / آفلاین')),
      const SizedBox(height: 10),
      OutlinedButton.icon(onPressed: _openIncomingRequests, icon: const Icon(Icons.bolt_outlined), label: const Text('درخواست‌های فوری ورودی')),
      const SizedBox(height: 10),
      OutlinedButton.icon(onPressed: _openPortfolioPanel, icon: const Icon(Icons.collections_outlined), label: const Text('مدیریت نمونه‌کارهای من')),
      const SizedBox(height: 10),
      OutlinedButton.icon(onPressed: _openServiceAreasPanel, icon: const Icon(Icons.location_on_outlined), label: const Text('مدیریت محدوده فعالیت')),
      const SizedBox(height: 10),
      OutlinedButton.icon(onPressed: _openSupportScreen, icon: const Icon(Icons.support_agent_outlined), label: const Text('پشتیبانی و گزارش تخلف')),
      const SizedBox(height: 10),
      OutlinedButton.icon(onPressed: widget.onSignOut, icon: const Icon(Icons.logout), label: const Text('خروج از حساب')),
    ],
    const SizedBox(height: 20),
    const Text('فرصت؛ بستری برای پیدا کردن خدمات و تبدیل مهارت به فرصت.', textAlign: TextAlign.center,
      style: TextStyle(color: Colors.black45)),
  ]);

  String _status(String? value) {
    switch (value) {
      case 'open': return 'در انتظار پیشنهاد';
      case 'quoted': return 'دارای پیشنهاد';
      case 'accepted': return 'پذیرفته‌شده';
      case 'in_progress': return 'در حال انجام';
      case 'completed': return 'تکمیل‌شده';
      case 'cancelled': return 'لغوشده';
      default: return value ?? 'نامشخص';
    }
  }
}
