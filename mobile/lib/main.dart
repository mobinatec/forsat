import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'api.dart';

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
      useMaterial3: true, colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF176B5B)),
      scaffoldBackgroundColor: const Color(0xFFF7F8F7),
      inputDecorationTheme: InputDecorationTheme(
        filled: true, fillColor: Colors.white,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(14)),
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
  bool requested = false, busy = false;
  final headline = TextEditingController(text: 'ارائه خدمات تخصصی');
  final bio = TextEditingController();
  String? error;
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
              if (!requested) {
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
                : Text(requested ? 'تأیید و ورود' : 'دریافت کد ورود')),
          ),
          if (requested) TextButton(
            onPressed: busy ? null : () => setState(() { requested = false; code.clear(); }),
            child: const Text('اصلاح شماره موبایل')),
          const SizedBox(height: 10),
        ]),
      ),
    ))),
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
  @override
  void initState() { super.initState(); _load(); }

  @override
  void didUpdateWidget(covariant HomeScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.signedIn != widget.signedIn) _load();
  }

  Future<void> _load() async {
    setState(() { loading = true; error = null; });
    try {
      final result = await Future.wait([
        widget.api.categories(),
        widget.api.services(categoryId: categoryId, query: search),
        if (widget.signedIn) widget.api.orders() else Future.value(<dynamic>[]),
      ]);
      if (mounted) setState(() { categories = result[0]; services = result[1]; orders = result[2]; });
    } on ApiException catch (e) {
      if (mounted) setState(() => error = e.message);
    } catch (_) { if (mounted) setState(() => error = 'دریافت اطلاعات با خطا مواجه شد.'); }
    finally { if (mounted) setState(() => loading = false); }
  }

  Future<void> _createOrder(Map<String, dynamic> service) async {
    if (!widget.signedIn) { final loggedIn = await widget.onRequireAuth(); if (!loggedIn) return; }
    final cat = service['category_id']?.toString();
    if (cat == null) return;
    final title = TextEditingController(text: 'درخواست ${service["title"] ?? "خدمت"}');
    final description = TextEditingController();
    final ok = await showModalBottomSheet<bool>(
      context: context, isScrollControlled: true,
      builder: (context) => Padding(
        padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(context).viewInsets.bottom + 24),
        child: Directionality(textDirection: TextDirection.rtl,
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text('ثبت درخواست خدمت', style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 16),
            TextField(controller: title, decoration: const InputDecoration(labelText: 'عنوان درخواست')),
            const SizedBox(height: 12),
            TextField(controller: description, maxLines: 3, decoration: const InputDecoration(labelText: 'توضیحات')),
            const SizedBox(height: 16),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('ثبت درخواست')),
          ]),
        ),
      ),
    );
    if (ok == true) {
      try {
        await widget.api.createOrder(categoryId: cat, serviceId: service['id']?.toString(),
          title: title.text.trim(), description: description.text);
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('درخواست شما ثبت شد.')));
          setState(() => tab = 1); await _load();
        }
      } on ApiException catch (e) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    }
    title.dispose(); description.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final pages = [_catalog(), _orders(), _profile()];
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
          NavigationDestination(icon: Icon(Icons.person_outline), label: 'حساب من'),
        ]),
    );
  }

  Widget _catalog() => RefreshIndicator(onRefresh: _load, child: ListView(padding: const EdgeInsets.all(16), children: [
    Text('چه خدمتی نیاز داری؟', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold)),
    const SizedBox(height: 6), const Text('متخصص مناسب را پیدا کن و درخواستت را ثبت کن.', style: TextStyle(color: Colors.black54)),
    const SizedBox(height: 18),
    TextField(textInputAction: TextInputAction.search,
      onSubmitted: (value) async { search = value; await _load(); },
      decoration: InputDecoration(hintText: 'جست‌وجوی خدمات...', prefixIcon: const Icon(Icons.search),
        suffixIcon: IconButton(icon: const Icon(Icons.close), onPressed: () async { search = ''; await _load(); }))),
    const SizedBox(height: 14),
    SizedBox(height: 42, child: ListView(scrollDirection: Axis.horizontal, children: [
      Padding(padding: const EdgeInsets.only(left: 8), child: ChoiceChip(label: const Text('همه'),
        selected: categoryId == null, onSelected: (_) async { categoryId = null; await _load(); })),
      ...categories.map((item) {
        final map = Map<String, dynamic>.from(item as Map); final id = map['id'].toString();
        return Padding(padding: const EdgeInsets.only(left: 8), child: ChoiceChip(label: Text(map['title']?.toString() ?? ''),
          selected: categoryId == id, onSelected: (_) async { categoryId = id; await _load(); }));
      }),
    ])),
    const SizedBox(height: 18),
    if (services.isEmpty) const Padding(padding: EdgeInsets.all(28), child: Center(child: Text('فعلاً خدمتی برای نمایش وجود ندارد.'))),
    ...services.map((item) {
      final service = Map<String, dynamic>.from(item as Map);
      final rawPrice = service['base_price_rial'];
      final price = rawPrice == null ? 'توافقی' : '${(int.tryParse(rawPrice.toString()) ?? 0) ~/ 10} تومان';
      return Card(margin: const EdgeInsets.only(bottom: 12), child: Padding(padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Row(children: [
            CircleAvatar(backgroundColor: Theme.of(context).colorScheme.primaryContainer, child: const Icon(Icons.handyman_outlined)),
            const SizedBox(width: 12),
            Expanded(child: Text(service['title']?.toString() ?? 'خدمت', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16))),
            Text(price, style: TextStyle(color: Theme.of(context).colorScheme.primary, fontWeight: FontWeight.bold)),
          ]),
          if ((service['description'] ?? '').toString().isNotEmpty) ...[
            const SizedBox(height: 10), Text(service['description'].toString(), maxLines: 2, overflow: TextOverflow.ellipsis),
          ],
          const SizedBox(height: 12),
          Align(alignment: Alignment.centerLeft, child: FilledButton.tonalIcon(
            onPressed: () => _createOrder(service), icon: const Icon(Icons.add), label: const Text('ثبت درخواست'))),
        ]),
      ));
    }),
  ]));

  Widget _orders() => !widget.signedIn ? Center(child: Column(mainAxisSize: MainAxisSize.min, children: [const Icon(Icons.lock_outline, size: 42), const SizedBox(height: 12), const Text('برای مشاهده درخواست‌ها وارد حساب شو.'), const SizedBox(height: 12), FilledButton(onPressed: widget.onRequireAuth, child: const Text('ورود به حساب'))])) : RefreshIndicator(onRefresh: _load,
    child: orders.isEmpty
      ? ListView(children: const [SizedBox(height: 140), Center(child: Text('هنوز درخواستی ثبت نکرده‌ای.'))])
      : ListView(padding: const EdgeInsets.all(16), children: orders.map((item) {
          final order = Map<String, dynamic>.from(item as Map);
          return Card(child: ListTile(leading: const CircleAvatar(child: Icon(Icons.assignment_outlined)),
            title: Text(order['title']?.toString() ?? 'درخواست'),
            subtitle: Text('وضعیت: ${_status(order["status"]?.toString())}')));
        }).toList()));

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
