import 'package:flutter/material.dart';
import 'api.dart';

class ProviderServiceAreasScreen extends StatefulWidget {
  const ProviderServiceAreasScreen({super.key, required this.api});
  final ForsatApi api;

  @override
  State<ProviderServiceAreasScreen> createState() => _ProviderServiceAreasScreenState();
}

class _ProviderServiceAreasScreenState extends State<ProviderServiceAreasScreen> {
  List<Map<String, dynamic>> areas = [];
  List<Map<String, dynamic>> provinces = [];
  List<Map<String, dynamic>> counties = [];
  String? selectedProvinceId;
  String? selectedCountyId;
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
      final results = await Future.wait([
        widget.api.providerServiceAreas(),
        widget.api.geoUnits(unitType: 'province'),
      ]);
      if (!mounted) return;
      setState(() {
        areas = results[0].map((x) => Map<String, dynamic>.from(x as Map)).toList();
        provinces = results[1].map((x) => Map<String, dynamic>.from(x as Map)).toList();
        if (selectedProvinceId != null && !provinces.any((x) => x['id'].toString() == selectedProvinceId)) {
          selectedProvinceId = null;
          selectedCountyId = null;
          counties = [];
        }
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => error = e.message);
    } catch (_) {
      if (mounted) setState(() => error = 'دریافت محدوده‌های فعالیت ممکن نشد.');
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<void> _selectProvince(String? id) async {
    setState(() {
      selectedProvinceId = id;
      selectedCountyId = null;
      counties = [];
    });
    if (id == null) return;
    try {
      final rows = await widget.api.geoUnits(parentId: id);
      if (mounted && selectedProvinceId == id) {
        setState(() => counties = rows.map((x) => Map<String, dynamic>.from(x as Map)).toList());
      }
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Future<void> _addArea() async {
    final geoUnitId = selectedCountyId ?? selectedProvinceId;
    if (geoUnitId == null) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('ابتدا استان یا شهرستان را انتخاب کنید.')));
      return;
    }
    setState(() => busy = true);
    try {
      await widget.api.addProviderServiceArea(geoUnitId);
      if (!mounted) return;
      setState(() { selectedCountyId = null; });
      await _load();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('محدوده فعالیت اضافه شد.')));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('ثبت محدوده فعالیت ناموفق بود.')));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> _deleteArea(Map<String, dynamic> area) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('حذف محدوده فعالیت'),
        content: Text('محدوده «${area['geo_unit_name'] ?? 'ثبت‌شده'}» حذف شود؟'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('انصراف')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('حذف')),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => busy = true);
    try {
      await widget.api.deleteProviderServiceArea(area['id'].toString());
      await _load();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('محدوده فعالیت حذف شد.')));
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  String _unitLabel(String? value) {
    switch (value) {
      case 'province': return 'استان';
      case 'county': return 'شهرستان';
      case 'city': return 'شهر';
      case 'district': return 'بخش';
      case 'village': return 'روستا';
      case 'tehran_region': return 'منطقه تهران';
      default: return 'محدوده';
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('محدوده فعالیت من')),
    body: loading
      ? const Center(child: CircularProgressIndicator())
      : RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text('کجا خدمات ارائه می‌کنی؟', style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 8),
                      const Text('استان یا شهرستان‌های تحت پوشش را مشخص کن تا درخواست‌های خارج از محدوده برایت ارسال نشوند.'),
                      const SizedBox(height: 14),
                      DropdownButtonFormField<String>(
                        value: selectedProvinceId,
                        decoration: const InputDecoration(labelText: 'استان'),
                        items: provinces.map((x) => DropdownMenuItem<String>(
                          value: x['id'].toString(), child: Text(x['name'].toString()),
                        )).toList(),
                        onChanged: busy ? null : _selectProvince,
                      ),
                      const SizedBox(height: 10),
                      DropdownButtonFormField<String>(
                        value: selectedCountyId,
                        decoration: const InputDecoration(labelText: 'شهرستان (اختیاری)'),
                        items: counties.map((x) => DropdownMenuItem<String>(
                          value: x['id'].toString(), child: Text(x['name'].toString()),
                        )).toList(),
                        onChanged: busy || selectedProvinceId == null ? null : (v) => setState(() => selectedCountyId = v),
                      ),
                      const SizedBox(height: 14),
                      FilledButton.icon(
                        onPressed: busy || (selectedProvinceId == null) ? null : _addArea,
                        icon: const Icon(Icons.add_location_alt_outlined),
                        label: Text(busy ? 'در حال ثبت...' : 'افزودن محدوده'),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 18),
              Text('محدوده‌های ثبت‌شده', style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 8),
              if (error != null) ...[
                Text(error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                TextButton(onPressed: _load, child: const Text('تلاش دوباره')),
              ] else if (areas.isEmpty)
                const Card(child: Padding(
                  padding: EdgeInsets.all(18),
                  child: Text('هنوز محدوده‌ای ثبت نکرده‌ای. تا قبل از ثبت محدوده، درخواست‌ها طبق قواعد عمومی تطبیق نمایش داده می‌شوند.'),
                ))
              else
                ...areas.map((area) => Card(
                  child: ListTile(
                    leading: const CircleAvatar(child: Icon(Icons.location_on_outlined)),
                    title: Text(area['geo_unit_name']?.toString() ?? (area['radius_meters'] != null
                      ? 'شعاع ${(area['radius_meters'] as num) / 1000} کیلومتر'
                      : 'محدوده جغرافیایی')),
                    subtitle: Text('${_unitLabel(area['geo_unit_type']?.toString())} · ${area['is_active'] == true ? 'فعال' : 'غیرفعال'}'),
                    trailing: IconButton(
                      tooltip: 'حذف محدوده',
                      onPressed: busy ? null : () => _deleteArea(area),
                      icon: const Icon(Icons.delete_outline, color: Colors.redAccent),
                    ),
                  ),
                )),
            ],
          ),
        ),
  );
}
