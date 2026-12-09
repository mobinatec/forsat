import 'package:material_ui/material_ui.dart';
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
  bool checking = true, signedIn = false;
  @override
  void initState() { super.initState(); _check(); }
  Future<void> _check() async {
    final value = await api.token;
    if (mounted) setState(() { signedIn = value != null; checking = false; });
  }
  @override
  Widget build(BuildContext context) {
    if (checking) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    return signedIn
      ? HomeScreen(api: api, onSignOut: () async {
          await api.clearToken(); if (mounted) setState(() => signedIn = false);
        })
      : LoginScreen(api: api, onSuccess: () { if (mounted) setState(() => signedIn = true); });
  }
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.api, required this.onSuccess});
  final ForsatApi api; final VoidCallback onSuccess;
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}
class _LoginScreenState extends State<LoginScreen> {
  final phone = TextEditingController(text: '+98'), code = TextEditingController();
  bool requested = false, busy = false;
  String? error;
  @override
  void dispose() { phone.dispose(); code.dispose(); super.dispose(); }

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
          const SizedBox(height: 32),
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
                widget.onSuccess();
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
          OutlinedButton.icon(
            onPressed: busy ? null : () async {
              await widget.api.enableDemoMode();
              widget.onSuccess();
            },
            icon: const Icon(Icons.science_outlined),
            label: const Text('ورود آزمایشی بدون پیامک'),
          ),
          const SizedBox(height: 8),
          const Text('حالت آزمایشی با اطلاعات نمونه روی همین گوشی اجرا می‌شود؛ سفارش‌ها به سرور ارسال نمی‌شوند.',
            textAlign: TextAlign.center, style: TextStyle(color: Colors.black45, fontSize: 12)),
        ]),
      ),
    ))),
  );
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.api, required this.onSignOut});
  final ForsatApi api; final VoidCallback onSignOut;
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

  Future<void> _load() async {
    setState(() { loading = true; error = null; });
    try {
      final result = await Future.wait([
        widget.api.categories(),
        widget.api.services(categoryId: categoryId, query: search),
        widget.api.orders(),
      ]);
      if (mounted) setState(() { categories = result[0]; services = result[1]; orders = result[2]; });
    } on ApiException catch (e) {
      if (mounted) setState(() => error = e.message);
    } catch (_) { if (mounted) setState(() => error = 'دریافت اطلاعات با خطا مواجه شد.'); }
    finally { if (mounted) setState(() => loading = false); }
  }

  Future<void> _createOrder(Map<String, dynamic> service) async {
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
      appBar: AppBar(title: Text(widget.api.isDemoMode ? 'فرصت · حالت آزمایشی' : 'فرصت',
        style: const TextStyle(fontWeight: FontWeight.bold)),
        actions: [IconButton(onPressed: _load, icon: const Icon(Icons.refresh))]),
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

  Widget _orders() => RefreshIndicator(onRefresh: _load,
    child: orders.isEmpty
      ? ListView(children: const [SizedBox(height: 140), Center(child: Text('هنوز درخواستی ثبت نکرده‌ای.'))])
      : ListView(padding: const EdgeInsets.all(16), children: orders.map((item) {
          final order = Map<String, dynamic>.from(item as Map);
          return Card(child: ListTile(leading: const CircleAvatar(child: Icon(Icons.assignment_outlined)),
            title: Text(order['title']?.toString() ?? 'درخواست'),
            subtitle: Text('وضعیت: ${_status(order["status"]?.toString())}')));
        }).toList()));

  Widget _profile() => ListView(padding: const EdgeInsets.all(20), children: [
    const CircleAvatar(radius: 38, child: Icon(Icons.person, size: 38)),
    const SizedBox(height: 12),
    Center(child: Text('حساب کاربری فرصت', style: Theme.of(context).textTheme.titleLarge)),
    const SizedBox(height: 8), const Center(child: Text('ورود با شماره موبایل', style: TextStyle(color: Colors.black54))),
    const SizedBox(height: 24),
    OutlinedButton.icon(onPressed: widget.onSignOut, icon: const Icon(Icons.logout), label: const Text('خروج از حساب')),
    const SizedBox(height: 20), const Text('نسخه آزمایشی ۰.۱.۰', textAlign: TextAlign.center, style: TextStyle(color: Colors.black45)),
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
