import 'package:flutter/material.dart';
import 'api.dart';

class SupportScreen extends StatefulWidget {
  const SupportScreen({super.key, required this.api});
  final ForsatApi api;

  @override
  State<SupportScreen> createState() => _SupportScreenState();
}

class _SupportScreenState extends State<SupportScreen> {
  List<Map<String, dynamic>> cases = [];
  bool loading = true;
  bool busy = false;
  String? error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() { loading = true; error = null; });
    try {
      final rows = await widget.api.mySupportCases();
      if (mounted) setState(() => cases = rows.map((x) => Map<String, dynamic>.from(x as Map)).toList());
    } on ApiException catch (e) {
      if (mounted) setState(() => error = e.message);
    } catch (_) {
      if (mounted) setState(() => error = 'دریافت درخواست‌های پشتیبانی ممکن نشد.');
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  String _status(String? value) {
    switch (value) {
      case 'open': return 'جدید';
      case 'in_progress': return 'در حال پیگیری';
      case 'resolved': return 'پاسخ داده‌شده';
      case 'closed': return 'بسته';
      default: return 'نامشخص';
    }
  }

  Future<void> _newCase() async {
    final subject = TextEditingController();
    final message = TextEditingController();
    final orderId = TextEditingController();
    String category = 'general';
    final result = await showDialog<bool>(
      context: context,
      builder: (context) => StatefulBuilder(builder: (context, setDialogState) => AlertDialog(
        title: const Text('ثبت درخواست پشتیبانی'),
        content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: subject, decoration: const InputDecoration(labelText: 'موضوع')),
          const SizedBox(height: 8),
          DropdownButtonFormField<String>(
            value: category,
            decoration: const InputDecoration(labelText: 'نوع درخواست'),
            items: const [
              DropdownMenuItem(value: 'general', child: Text('عمومی')),
              DropdownMenuItem(value: 'order', child: Text('پیگیری سفارش')),
              DropdownMenuItem(value: 'payment', child: Text('پرداخت')),
              DropdownMenuItem(value: 'safety', child: Text('گزارش تخلف یا ایمنی')),
              DropdownMenuItem(value: 'provider', child: Text('متخصص و احراز هویت')),
              DropdownMenuItem(value: 'technical', child: Text('مشکل فنی')),
            ],
            onChanged: (value) => setDialogState(() => category = value ?? 'general'),
          ),
          const SizedBox(height: 8),
          TextField(controller: orderId, decoration: const InputDecoration(labelText: 'شناسه سفارش (اختیاری)'), textDirection: TextDirection.ltr),
          const SizedBox(height: 8),
          TextField(controller: message, minLines: 3, maxLines: 5, decoration: const InputDecoration(labelText: 'شرح درخواست')),
        ])),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('انصراف')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('ثبت درخواست')),
        ],
      )),
    );
    if (result != true) return;
    if (subject.text.trim().length < 3 || message.text.trim().length < 5) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('موضوع و شرح درخواست را کامل وارد کنید.')));
      return;
    }
    setState(() => busy = true);
    try {
      await widget.api.createSupportCase(
        subject: subject.text.trim(),
        message: message.text.trim(),
        category: category,
        orderId: orderId.text.trim().isEmpty ? null : orderId.text.trim(),
      );
      await _load();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('درخواست شما ثبت شد.')));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('ثبت درخواست ناموفق بود.')));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('پشتیبانی فرصت')),
    floatingActionButton: FloatingActionButton.extended(
      onPressed: busy ? null : _newCase,
      icon: const Icon(Icons.add_comment_outlined),
      label: const Text('درخواست جدید'),
    ),
    body: loading
      ? const Center(child: CircularProgressIndicator())
      : RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 90),
            children: [
              const Text('درخواست‌ها و گزارش‌های ثبت‌شده را از این بخش پیگیری کنید. پاسخ پشتیبانی در همین گفتگو نمایش داده می‌شود.'),
              const SizedBox(height: 14),
              if (error != null) ...[
                Text(error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                TextButton(onPressed: _load, child: const Text('تلاش دوباره')),
              ] else if (cases.isEmpty)
                const Card(child: Padding(padding: EdgeInsets.all(20), child: Text('هنوز درخواست پشتیبانی ثبت نکرده‌اید.')))
              else
                ...cases.map((item) => Card(
                  child: ListTile(
                    leading: const CircleAvatar(child: Icon(Icons.support_agent)),
                    title: Text(item['subject']?.toString() ?? 'درخواست پشتیبانی'),
                    subtitle: Text('${_status(item['status']?.toString())} · ${item['order_id'] == null ? 'عمومی' : 'مرتبط با سفارش'}'),
                    trailing: const Icon(Icons.chevron_left),
                    onTap: () => Navigator.push(context, MaterialPageRoute(
                      builder: (_) => SupportCaseDetailScreen(api: widget.api, caseId: item['id'].toString()),
                    )),
                  ),
                )),
            ],
          ),
        ),
  );
}

class SupportCaseDetailScreen extends StatefulWidget {
  const SupportCaseDetailScreen({super.key, required this.api, required this.caseId});
  final ForsatApi api;
  final String caseId;

  @override
  State<SupportCaseDetailScreen> createState() => _SupportCaseDetailScreenState();
}

class _SupportCaseDetailScreenState extends State<SupportCaseDetailScreen> {
  Map<String, dynamic>? detail;
  final reply = TextEditingController();
  bool loading = true;
  bool busy = false;
  String? error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    reply.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final data = await widget.api.getSupportCase(widget.caseId);
      if (mounted) setState(() { detail = data; error = null; });
    } on ApiException catch (e) {
      if (mounted) setState(() => error = e.message);
    } catch (_) {
      if (mounted) setState(() => error = 'دریافت گفتگو ممکن نشد.');
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<void> _send() async {
    if (reply.text.trim().length < 2) return;
    setState(() => busy = true);
    try {
      await widget.api.replySupportCase(widget.caseId, reply.text.trim());
      reply.clear();
      await _load();
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final messages = (detail?['messages'] as List?) ?? const [];
    final closed = detail?['status'] == 'closed';
    return Scaffold(
      appBar: AppBar(title: Text(detail?['subject']?.toString() ?? 'گفتگوی پشتیبانی')),
      body: loading
        ? const Center(child: CircularProgressIndicator())
        : error != null
          ? Center(child: Text(error!))
          : Column(children: [
              Padding(
                padding: const EdgeInsets.all(12),
                child: Row(children: [
                  Expanded(child: Text('${detail?['status'] == 'resolved' ? 'پاسخ داده‌شده' : detail?['status'] == 'in_progress' ? 'در حال پیگیری' : detail?['status'] == 'closed' ? 'بسته' : 'جدید'} · ${detail?['category'] ?? 'عمومی'}')),
                  if (detail?['order_id'] != null) const Icon(Icons.receipt_long_outlined, size: 18),
                ]),
              ),
              Expanded(child: ListView(
                padding: const EdgeInsets.all(12),
                children: messages.map((raw) {
                  final item = Map<String, dynamic>.from(raw as Map);
                  final isAdmin = item['author_role'] == 'admin';
                  return Align(
                    alignment: isAdmin ? Alignment.centerLeft : Alignment.centerRight,
                    child: Container(
                      constraints: const BoxConstraints(maxWidth: 340),
                      margin: const EdgeInsets.only(bottom: 10),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: isAdmin ? Theme.of(context).colorScheme.primaryContainer : Theme.of(context).colorScheme.surfaceContainerHighest,
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(isAdmin ? 'پشتیبانی فرصت' : 'شما', style: const TextStyle(fontWeight: FontWeight.bold)),
                        const SizedBox(height: 6),
                        Text(item['body']?.toString() ?? ''),
                      ]),
                    ),
                  );
                }).toList(),
              )),
              if (!closed) SafeArea(child: Padding(
                padding: const EdgeInsets.all(12),
                child: Row(children: [
                  Expanded(child: TextField(controller: reply, minLines: 1, maxLines: 4, decoration: const InputDecoration(hintText: 'پیام خود را بنویسید…'))),
                  const SizedBox(width: 8),
                  IconButton.filled(onPressed: busy ? null : _send, icon: const Icon(Icons.send)),
                ]),
              )),
            ]),
    );
  }
}
