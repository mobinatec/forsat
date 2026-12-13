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
          'API_BASE_URL', defaultValue: 'https://forsat.mobinatec.ir'))
          .replaceFirst(RegExp(r'/+$'), '');

  final String baseUrl;
  static const _storage = FlutterSecureStorage();
  static const _tokenKey = 'forsat_access_token';
  Future<String?> get token => _storage.read(key: _tokenKey);
  Future<void> saveToken(String value) => _storage.write(key: _tokenKey, value: value);
  Future<void> clearToken() => _storage.delete(key: _tokenKey);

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


  Future<bool> developmentLoginEnabled() async {
    final mode = await get('/api/v1/auth/mode');
    return mode['dev_login_enabled'] == true;
  }

  Future<void> developmentLogin(String phone) async {
    final result = await post('/api/v1/auth/dev-login', body: {'phone': phone});
    final value = result['access_token']?.toString();
    if (value == null || value.isEmpty) throw ApiException('پاسخ ورود آزمایشی معتبر نیست.');
    await saveToken(value);
  }

  Future<Map<String, dynamic>> wallet() async => get('/api/v1/wallet', authenticated: true);

  Future<Map<String, dynamic>> loyalty() async => get('/api/v1/loyalty/me', authenticated: true);

  Future<Map<String, dynamic>> redeemLoyalty() async => post('/api/v1/loyalty/redeem', authenticated: true);

  Future<Map<String, dynamic>> sandboxTopUp({required int amountRial, required String idempotencyKey}) async =>
      post('/api/v1/wallet/sandbox/topups', authenticated: true, body: {
        'amount_rial': amountRial, 'idempotency_key': idempotencyKey,
      });

  Future<Map<String, dynamic>> createSandboxPayment({required String orderId, required String method, required String idempotencyKey, String? couponCode}) async =>
      post('/api/v1/payments/sandbox/intents', authenticated: true, body: {
        'order_id': orderId, 'payment_method': method, 'idempotency_key': idempotencyKey,
        if (couponCode != null && couponCode.trim().isNotEmpty) 'coupon_code': couponCode.trim().toUpperCase(),
      });

  Future<Map<String, dynamic>> confirmSandboxPayment(String intentId, {required String outcome}) async =>
      post('/api/v1/payments/sandbox/intents/$intentId/confirm', authenticated: true, body: {'outcome': outcome});

  Future<Map<String, dynamic>> orderPayment(String orderId) async =>
      get('/api/v1/orders/$orderId/payment', authenticated: true);

  Future<Map<String, dynamic>> refundSandboxPayment(String intentId) async =>
      post('/api/v1/payments/sandbox/intents/$intentId/refund', authenticated: true);

  Future<List<dynamic>> incomingCalls() async =>
      ((await get('/api/v1/calls/incoming', authenticated: true))['items'] as List?) ?? const [];

  Future<Map<String, dynamic>> createCall(String orderId) async =>
      post('/api/v1/calls', authenticated: true, body: {'order_id': orderId});

  Future<Map<String, dynamic>> respondToCall(String callId, String decision) async =>
      post('/api/v1/calls/$callId/respond', authenticated: true, body: {'decision': decision});

  Future<Map<String, dynamic>> getCall(String callId) async =>
      get('/api/v1/calls/$callId', authenticated: true);

  Future<Map<String, dynamic>> sendCallSignal(String callId, {required String kind, required Map<String, dynamic> payload}) async =>
      post('/api/v1/calls/$callId/signal', authenticated: true, body: {'kind': kind, 'payload': payload});

  Future<Map<String, dynamic>> endCall(String callId) async =>
      post('/api/v1/calls/$callId/end', authenticated: true);

  Future<List<dynamic>> categories() async =>
      ((await get('/api/v1/categories'))['items'] as List?) ?? const [];

  Future<List<dynamic>> services({String? categoryId, String? query}) async {
    final params = <String, String>{};
    if (categoryId != null) params['category_id'] = categoryId;
    if (query != null && query.trim().length >= 2) params['q'] = query.trim();
    return ((await get('/api/v1/services', query: params))['items'] as List?) ?? const [];
  }

  Future<Map<String, dynamic>> suggestServices(String description) async =>
      post('/api/v1/assistant/suggest', body: {'description': description});

  Future<List<dynamic>> nearbyServices({required double latitude, required double longitude, double radiusKm = 10}) async {
    final result = await get('/api/v1/services/nearby', query: {'latitude': latitude.toString(), 'longitude': longitude.toString(), 'radius_km': radiusKm.toString(), 'page_size': '30'});
    return result['items'] is List ? result['items'] as List : const [];
  }

  Future<List<dynamic>> orders() async {
    final result = await get('/api/v1/orders', authenticated: true);
    return result['data'] is List ? result['data'] as List : const [];
  }

  Future<List<dynamic>> incomingProviderOrders() async {
    final result = await get('/api/v1/provider/orders/incoming', authenticated: true);
    return result['data'] is List ? result['data'] as List : const [];
  }

  Future<void> acceptImmediateOrder(String orderId) async {
    await post('/api/v1/orders/$orderId/accept', authenticated: true);
  }

  Future<void> submitOrderQuote(String orderId, {required int priceRial, String? message}) async {
    await post('/api/v1/orders/$orderId/quotes', authenticated: true, body: {
      'price_rial': priceRial,
      if (message != null && message.trim().isNotEmpty) 'message': message.trim(),
    });
  }

  Future<List<dynamic>> orderQuotes(String orderId) async {
    final result = await get('/api/v1/orders/$orderId/quotes', authenticated: true);
    return result['data'] is List ? result['data'] as List : const [];
  }

  Future<void> acceptOrderQuote(String orderId, String quoteId) async {
    await post('/api/v1/orders/$orderId/quotes/$quoteId/accept', authenticated: true);
  }

  Future<Map<String, dynamic>> createProviderProfile({required String headline, String? bio}) async =>
      post('/api/v1/providers/me', authenticated: true, body: {
        'headline': headline,
        if (bio != null && bio.trim().isNotEmpty) 'bio': bio.trim(),
      });

  Future<Map<String, dynamic>> providerProfile() async =>
      get('/api/v1/providers/me', authenticated: true);

  Future<Map<String, dynamic>> setProviderAvailability(bool online) async =>
      patch('/api/v1/providers/me/availability', authenticated: true, body: {'is_accepting_orders': online});

  Future<List<dynamic>> geoUnits({String? unitType, String? parentId}) async {
    final query = <String, String>{
      if (unitType != null) 'unit_type': unitType,
      if (parentId != null) 'parent_id': parentId,
    };
    return ((await get('/api/v1/geo/units', query: query))['items'] as List?) ?? const [];
  }

  Future<List<dynamic>> providerServiceAreas() async =>
      ((await get('/api/v1/providers/me/service-areas', authenticated: true))['items'] as List?) ?? const [];

  Future<Map<String, dynamic>> addProviderServiceArea(String geoUnitId) async =>
      post('/api/v1/providers/me/service-areas', authenticated: true, body: {'geo_unit_id': geoUnitId});

  Future<void> deleteProviderServiceArea(String areaId) async {
    final headers = <String, String>{'Accept': 'application/json'};
    final value = await token;
    if (value != null) headers['Authorization'] = 'Bearer $value';
    final response = await http.delete(_uri('/api/v1/providers/me/service-areas/$areaId'), headers: headers);
    if (response.statusCode != 204) _decode(response);
  }

  Future<List<dynamic>> mySupportCases() async =>
      ((await get('/api/v1/support/cases', authenticated: true))['items'] as List?) ?? const [];

  Future<Map<String, dynamic>> getSupportCase(String caseId) async =>
      get('/api/v1/support/cases/$caseId', authenticated: true);

  Future<Map<String, dynamic>> createSupportCase({
    required String subject,
    required String message,
    String category = 'general',
    String? orderId,
  }) async => post('/api/v1/support/cases', authenticated: true, body: {
    'subject': subject,
    'message': message,
    'category': category,
    if (orderId != null && orderId.isNotEmpty) 'order_id': orderId,
  });

  Future<Map<String, dynamic>> replySupportCase(String caseId, String message) async =>
      post('/api/v1/support/cases/$caseId/messages', authenticated: true, body: {'body': message});

  Future<Map<String, dynamic>> publicProviderProfile(String providerId) async =>
      get('/api/v1/providers/$providerId/public');

  Uri mediaUri(String path) => Uri.parse('$baseUrl$path');

  Future<List<dynamic>> myPortfolio() async =>
      ((await get('/api/v1/providers/me/portfolio', authenticated: true))['items'] as List?) ?? const [];

  Future<Map<String, dynamic>> uploadPortfolioItem({
    required String title, required String category, String? description, required String filePath,
  }) async {
    final request = http.MultipartRequest('POST', _uri('/api/v1/providers/me/portfolio'));
    final value = await token;
    if (value != null) request.headers['Authorization'] = 'Bearer $value';
    request.fields['title'] = title;
    request.fields['category'] = category;
    if (description != null && description.trim().isNotEmpty) request.fields['description'] = description.trim();
    request.files.add(await http.MultipartFile.fromPath('file', filePath));
    final streamed = await request.send();
    return _decode(await http.Response.fromStream(streamed));
  }

  Future<Map<String, dynamic>> updatePortfolioItem(String id, {String? title, String? category, String? description}) async =>
      patch('/api/v1/providers/me/portfolio/$id', authenticated: true, body: {
        if (title != null) 'title': title,
        if (category != null) 'category': category,
        if (description != null) 'description': description,
      });

  Future<void> deletePortfolioItem(String id) async {
    final headers = <String, String>{'Accept': 'application/json'};
    final value = await token;
    if (value != null) headers['Authorization'] = 'Bearer $value';
    final response = await http.delete(_uri('/api/v1/providers/me/portfolio/$id'), headers: headers);
    if (response.statusCode != 204) _decode(response);
  }

  Future<Map<String, dynamic>> patch(String path, {Map<String, dynamic>? body, bool authenticated = false}) async {
    final headers = <String, String>{'Accept': 'application/json', 'Content-Type': 'application/json'};
    if (authenticated) {
      final value = await token;
      if (value != null) headers['Authorization'] = 'Bearer $value';
    }
    return _decode(await http.patch(_uri(path), headers: headers, body: jsonEncode(body ?? const {})));
  }

  Future<Map<String, dynamic>> createService({
    required String categoryId, required String title, String? description,
    String pricingMode = 'quote', int? basePriceRial,
  }) async => post('/api/v1/services', authenticated: true, body: {
    'category_id': categoryId, 'title': title,
    if (description != null && description.trim().isNotEmpty) 'description': description.trim(),
    'pricing_mode': pricingMode,
    if (basePriceRial != null) 'base_price_rial': basePriceRial,
  });

  Future<void> createProviderReview({required String orderId, required int rating, required String comment}) async =>
      post('/api/v1/orders/$orderId/provider-review', authenticated: true, body: {
        'rating': rating, 'comment': comment,
      });

  Future<Map<String, dynamic>> createOrder({
    required String categoryId, required String title,
    String? description, String? serviceId, DateTime? scheduledAt,
    String requestMode = "marketplace", String? targetProviderId,
    double? latitude, double? longitude,
  }) async {
    return post('/api/v1/orders', authenticated: true, body: {
      'category_id': categoryId, 'title': title,
      if (description != null && description.trim().isNotEmpty) 'description': description.trim(),
      if (serviceId != null) 'service_id': serviceId,
      if (scheduledAt != null) 'scheduled_at': scheduledAt.toUtc().toIso8601String(),
      'request_mode': requestMode,
      if (targetProviderId != null) 'target_provider_id': targetProviderId,
      if (latitude != null && longitude != null) 'location_latitude': latitude,
      if (latitude != null && longitude != null) 'location_longitude': longitude,
    });
  }

  Future<Map<String, dynamic>> updateProviderLiveLocation({required double latitude, required double longitude, double? accuracyMeters}) async {
    final value = await token;
    final response = await http.put(_uri('/api/v1/providers/me/live-location'),
      headers: {'Accept':'application/json','Content-Type':'application/json', if (value != null) 'Authorization':'Bearer $value'},
      body: jsonEncode({'latitude':latitude,'longitude':longitude,'accuracy_meters':accuracyMeters,'consented':true}));
    return _decode(response);
  }

  Future<void> stopProviderLiveLocation() async {
    final value = await token;
    final response = await http.delete(_uri('/api/v1/providers/me/live-location'),
      headers: {'Accept':'application/json', if (value != null) 'Authorization':'Bearer $value'});
    if (response.statusCode != 200) _decode(response);
  }

  Future<List<dynamic>> nearbyProviders(String orderId, {double radiusKm = 25}) async {
    final result = await get('/api/v1/orders/$orderId/nearby-providers', authenticated: true,
      query: {'radius_km': radiusKm.toString(), 'limit': '30'});
    return result['items'] is List ? result['items'] as List : const [];
  }

  Future<void> cancelOrder(String orderId) async =>
      post('/api/v1/orders/$orderId/cancel', authenticated: true);
}
