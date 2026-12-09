import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;

class ApiException implements Exception {
  ApiException(this.message, {this.statusCode});
  final String message;
  final int? statusCode;
  @override
  String toString() => message;
}

class ForsatApi {
  ForsatApi({String? baseUrl})
      : baseUrl = (baseUrl ?? const String.fromEnvironment(
          'API_BASE_URL', defaultValue: 'http://10.0.2.2:58000'))
          .replaceFirst(RegExp(r'/+$'), '');

  final String baseUrl;
  static const _storage = FlutterSecureStorage();
  static const _tokenKey = 'forsat_access_token';
  static const _demoToken = 'forsat-local-demo-session';
  bool _demoMode = false;
  final List<Map<String, dynamic>> _demoOrders = [];

  bool get isDemoMode => _demoMode;
  Future<String?> get token async {
    final value = await _storage.read(key: _tokenKey);
    if (value == _demoToken) _demoMode = true;
    return value;
  }
  Future<void> enableDemoMode() async {
    _demoMode = true;
    await _storage.write(key: _tokenKey, value: _demoToken);
  }
  Future<void> saveToken(String value) async {
    _demoMode = false;
    await _storage.write(key: _tokenKey, value: value);
  }
  Future<void> clearToken() async {
    _demoMode = false;
    _demoOrders.clear();
    await _storage.delete(key: _tokenKey);
  }

  Uri _uri(String path, [Map<String, String>? query]) =>
      Uri.parse('$baseUrl$path').replace(queryParameters: query);

  Future<Map<String, dynamic>> get(String path,
      {Map<String, String>? query, bool authenticated = false}) async {
    final headers = <String, String>{'Accept': 'application/json'};
    if (authenticated) {
      final value = await token;
      if (value != null) headers['Authorization'] = 'Bearer $value';
    }
    return _decode(await http.get(_uri(path, query), headers: headers));
  }

  Future<Map<String, dynamic>> post(String path,
      {Map<String, dynamic>? body, bool authenticated = false}) async {
    final headers = <String, String>{
      'Accept': 'application/json', 'Content-Type': 'application/json',
    };
    if (authenticated) {
      final value = await token;
      if (value != null) headers['Authorization'] = 'Bearer $value';
    }
    return _decode(await http.post(_uri(path), headers: headers, body: jsonEncode(body ?? const {})));
  }

  Map<String, dynamic> _decode(http.Response response) {
    dynamic decoded;
    try {
      decoded = response.body.isEmpty ? <String, dynamic>{} : jsonDecode(response.body);
    } catch (_) {
      decoded = <String, dynamic>{'detail': response.body};
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      final detail = decoded is Map ? decoded['detail'] : null;
      throw ApiException(detail?.toString() ?? 'خطای سرور (\${response.statusCode})',
          statusCode: response.statusCode);
    }
    if (decoded is Map<String, dynamic>) return decoded;
    return <String, dynamic>{'data': decoded};
  }

  Future<void> requestOtp(String phone) async =>
      post('/api/v1/auth/otp/request', body: {'phone': phone});

  Future<void> verifyOtp(String phone, String code) async {
    final result = await post('/api/v1/auth/otp/verify', body: {'phone': phone, 'code': code});
    final value = result['access_token']?.toString();
    if (value == null || value.isEmpty) throw ApiException('پاسخ ورود از سرور معتبر نیست.');
    await saveToken(value);
  }

  Future<List<dynamic>> categories() async {
    if (_demoMode) {
      return const [
        {'id': 'demo-home', 'title': 'خدمات منزل'},
        {'id': 'demo-tech', 'title': 'فنی و تأسیسات'},
        {'id': 'demo-clean', 'title': 'نظافت'},
      ];
    }
    return ((await get('/api/v1/categories'))['items'] as List?) ?? const [];
  }

  Future<List<dynamic>> services({String? categoryId, String? query}) async {
    if (_demoMode) {
      final demo = <Map<String, dynamic>>[
        {'id': 'demo-service-1', 'category_id': 'demo-home', 'title': 'نصب و تعمیر شیرآلات', 'description': 'نصب، تعویض و رفع نشتی شیرآلات منزل', 'base_price_rial': 850000},
        {'id': 'demo-service-2', 'category_id': 'demo-tech', 'title': 'تعمیر کولر و پکیج', 'description': 'عیب‌یابی و سرویس تجهیزات سرمایشی و گرمایشی', 'base_price_rial': 1200000},
        {'id': 'demo-service-3', 'category_id': 'demo-clean', 'title': 'نظافت منزل', 'description': 'نظافت دوره‌ای و نظافت پس از جابه‌جایی', 'base_price_rial': null},
      ];
      return demo.where((item) {
        final categoryMatches = categoryId == null || item['category_id'] == categoryId;
        final q = (query ?? '').trim();
        final queryMatches = q.length < 2 ||
            ('${item['title']} ${item['description']}')
                .toLowerCase().contains(q.toLowerCase());
        return categoryMatches && queryMatches;
      }).toList();
    }
    final params = <String, String>{};
    if (categoryId != null) params['category_id'] = categoryId;
    if (query != null && query.trim().length >= 2) params['q'] = query.trim();
    return ((await get('/api/v1/services', query: params))['items'] as List?) ?? const [];
  }

  Future<List<dynamic>> orders() async {
    if (_demoMode) return List<dynamic>.from(_demoOrders.reversed);
    final result = await get('/api/v1/orders', authenticated: true);
    return result['data'] is List ? result['data'] as List : const [];
  }

  Future<void> createOrder({
    required String categoryId, required String title,
    String? description, String? serviceId,
  }) async {
    if (_demoMode) {
      _demoOrders.add({
        'id': 'demo-order-${DateTime.now().microsecondsSinceEpoch}',
        'category_id': categoryId,
        'service_id': serviceId,
        'title': title,
        'description': description,
        'status': 'open',
      });
      return;
    }
    await post('/api/v1/orders', authenticated: true, body: {
      'category_id': categoryId, 'title': title,
      if (description != null && description.trim().isNotEmpty) 'description': description.trim(),
      if (serviceId != null) 'service_id': serviceId,
    });
  }
}
