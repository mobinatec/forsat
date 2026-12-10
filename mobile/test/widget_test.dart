import 'package:flutter_test/flutter_test.dart';
import 'package:forsat_mobile/api.dart';

void main() {
  test('API base URL removes trailing slash', () {
    final api = ForsatApi(baseUrl: 'https://example.com/');
    expect(api.baseUrl, 'https://example.com');
  });
}
