// FaceApp 手机端 — API 客户端
//
// 契约与后端 `backend/routers/*` 一一对应：
//   POST /api/user/login              登录拿令牌
//   POST /api/assessments             上传检测（带 Idempotency-Key，弱网重试不重复建记录）
//   POST /api/assessments/burst       连拍多帧（服务端取指标中位数降噪）
//   GET  /api/assessments             我的历史
//   GET  /api/assessments/{id}        详情
//   GET  /api/assessments/{id}/image  原图（需令牌）
//   GET  /api/trend                   趋势报告（服务端是唯一真源）
//   POST /api/assessments/{id}/ai     生成护肤建议（SSE 推流）
//
// 错误统一是 {code, message}，调用方按 code 显示中文提示（见 ApiException）。

import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import 'package:dio/dio.dart';

import 'store.dart';

class ApiException implements Exception {
  final String code;
  final String message;
  final int? status;
  ApiException(this.code, this.message, [this.status]);
  @override
  String toString() => '[$code] $message';
}

class ApiClient {
  ApiClient({Dio? dio})
      : _dio = dio ??
            Dio(BaseOptions(
              connectTimeout: const Duration(seconds: 5),
              sendTimeout: const Duration(seconds: 60),
              receiveTimeout: const Duration(seconds: 120),
              headers: {'Accept': 'application/json'},
              validateStatus: (_) => true,
            ));

  final Dio _dio;
  String baseUrl = '';
  void Function()? onUnauthorized;
  bool get hasToken => _dio.options.headers.containsKey('Authorization');
  bool _active = true;

  void deactivate() {
    _active = false;
    onUnauthorized = null;
    setToken(null);
  }

  static Future<ApiClient> create() async {
    final s = await AppStore.loadServer();
    final client = ApiClient();
    if (s.host.isNotEmpty) client.setServer(s.host, s.port);
    final token = await AppStore.loadToken();
    if (token != null) client.setToken(token);
    return client;
  }

  void setServer(String host, int port) {
    final next = 'http://$host:$port';
    if (baseUrl.isNotEmpty && baseUrl != next) setToken(null);
    baseUrl = next;
    _dio.options.baseUrl = baseUrl;
  }

  void setToken(String? token) {
    if (token == null || token.isEmpty) {
      _dio.options.headers.remove('Authorization');
    } else {
      _dio.options.headers['Authorization'] = 'Bearer $token';
    }
  }

  // ── 连通性 ──
  Future<Map<String, dynamic>> ping() async {
    final r = await _dio.get('$baseUrl/api/ping');
    return _ok(r);
  }

  // ── 登录 ──
  Future<Map<String, dynamic>> login(String username, String password) async {
    final r = await _dio.post('$baseUrl/api/user/login',
        data: {'username': username, 'password': password});
    final data = await _ok(r, authenticated: false);
    final token = data['token'] as String;
    await AppStore.saveToken(token);
    setToken(token);
    return data;
  }

  Future<void> logout() async {
    final authorization = _dio.options.headers['Authorization'] as String?;
    try {
      await _dio.post('$baseUrl/api/user/logout');
    } finally {
      await clearSession(expectedAuthorization: authorization);
    }
  }

  Future<Map<String, dynamic>> register(
      String username, String password) async {
    final r = await _dio.post('$baseUrl/api/user/register',
        data: {'username': username, 'password': password});
    final data = await _ok(r, authenticated: false);
    final token = data['token'] as String;
    await AppStore.saveToken(token);
    setToken(token);
    return data;
  }

  Future<Map<String, dynamic>> profile() async =>
      _ok(await _dio.get('$baseUrl/api/user/profile'));

  Future<bool> clearSession({String? expectedAuthorization}) async {
    final authorization =
        expectedAuthorization ?? _dio.options.headers['Authorization'];
    if (!_active ||
        authorization is! String ||
        authorization != _dio.options.headers['Authorization']) {
      return false;
    }
    final removed =
        await AppStore.removeTokenIfMatches(authorization.substring(7));
    if (!_active || authorization != _dio.options.headers['Authorization']) {
      return false;
    }
    setToken(null);
    return removed;
  }

  // ── 检测 ──
  /// 上传一张照片做检测。
  ///
  /// 会自动带 `Idempotency-Key`：网络超时后用户再点一次，**不会重复建记录**。
  Future<Map<String, dynamic>> analyze(String filePath,
      {String gender = 'female',
      String? idempotencyKey,
      void Function(int sent, int total)? onProgress}) async {
    final key = idempotencyKey ?? _newKey();
    final form = FormData.fromMap({
      'image': await MultipartFile.fromFile(filePath, filename: 'photo.jpg'),
      'gender': gender,
      'source': 'mobile',
    });
    final r = await _dio.post('$baseUrl/api/assessments',
        data: form,
        options: Options(headers: {'Idempotency-Key': key}),
        onSendProgress: onProgress);
    return _ok(r);
  }

  /// **连拍多帧**（推荐路径）：服务端对这些帧逐项取中位数再评分。
  ///
  /// 依据实测（docs/移动端方案/18-视频重复性分析.md）：
  /// 同一段视频里单帧痘痘分数极差 98 分，5 帧中位数降到 46.6（−53%）。
  Future<Map<String, dynamic>> analyzeBurst(List<String> filePaths,
      {String gender = 'female',
      String? idempotencyKey,
      void Function(int sent, int total)? onProgress}) async {
    assert(filePaths.isNotEmpty, '至少需要 1 张');
    final key = idempotencyKey ?? _newKey();
    final files = <MultipartFile>[];
    for (var i = 0; i < filePaths.length; i++) {
      files.add(
          await MultipartFile.fromFile(filePaths[i], filename: 'frame_$i.jpg'));
    }
    final form = FormData();
    for (final f in files) {
      form.files.add(MapEntry('images', f));
    }
    form.fields.add(MapEntry('gender', gender));
    form.fields.add(const MapEntry('source', 'mobile'));

    final r = await _dio.post('$baseUrl/api/assessments/burst',
        data: form,
        options: Options(headers: {'Idempotency-Key': key}),
        onSendProgress: onProgress);
    return _ok(r);
  }

  // ── 历史 / 详情 / 图片 ──
  Future<Map<String, dynamic>> history({int page = 1, int size = 20}) async {
    final r = await _dio.get('$baseUrl/api/assessments',
        queryParameters: {'page': page, 'size': size});
    return _ok(r);
  }

  Future<Map<String, dynamic>> detail(int id) async {
    final r = await _dio.get('$baseUrl/api/assessments/$id');
    return _ok(r);
  }

  /// 图片 URL 带上令牌不现实（<img> 无法加头），所以走下载字节。
  Future<List<int>> imageBytes(int id) async {
    final r = await _dio.get('$baseUrl/api/assessments/$id/image',
        options: Options(responseType: ResponseType.bytes));
    if (r.statusCode != 200) {
      if (r.statusCode == 401) await _ok(r);
      throw ApiException('IMAGE_UNAVAILABLE', '图片获取失败', r.statusCode);
    }
    return r.data as List<int>;
  }

  // ── 趋势（服务端是唯一真源）──
  /// 趋势报告。
  ///
  /// 服务端返回**结论 + 原因 + 计数**，不是光秃秃一个点数组：
  /// `status` / `reason` / `points` / `protocol` / `protocol_label` / `counts`。
  /// 判定规则（含 `quality_flag='ok'`、最少 3 点、时间窗区分）全在
  /// `services/history_service.py: trend_report()`，客户端不要自己再算一遍。
  ///
  /// `days` 为空表示全部时间。
  Future<Map<String, dynamic>> trend({int? days}) async {
    final r = await _dio.get('$baseUrl/api/trend',
        queryParameters: days == null ? null : {'days': days});
    return _ok(r);
  }

  // ── AI 建议（SSE 推流）──
  /// 为一条**已落库**的检测记录生成护肤建议，边收边显示。
  ///
  /// 事件流每项形如 `{'event': 'meta'|'chunk'|'done', 'data': {...}}`。
  /// 服务端保证：AI 失败会降级成规则建议，`done.data.detail` 永远非空。
  ///
  /// `force` 为 true 时忽略已有建议强制重新生成。
  Stream<Map<String, dynamic>> aiSuggestion(int id, {bool force = false}) async* {
    final r = await _dio.post(
      '$baseUrl/api/assessments/$id/ai',
      queryParameters: force ? {'force': 1} : null,
      options: Options(
        responseType: ResponseType.stream,
        headers: {'Accept': 'text/event-stream'},
      ),
    );

    final status = r.statusCode ?? 0;
    final body = r.data is ResponseBody ? r.data as ResponseBody : null;

    if (status < 200 || status >= 300) {
      // 错误体是普通 JSON，必须先读出来才能拿到 code/message
      final text = body == null ? '' : await _readAll(body.stream);
      throw _errorFromBody(status, text);
    }
    if (body == null) {
      throw ApiException('AI_NO_STREAM', '服务端没有返回事件流', status);
    }
    yield* _sseEvents(body.stream);
  }

  Future<String> _readAll(Stream<List<int>> stream) async {
    final buf = BytesBuilder(copy: false);
    await for (final chunk in stream) {
      buf.add(chunk);
    }
    return utf8.decode(buf.takeBytes(), allowMalformed: true);
  }

  ApiException _errorFromBody(int status, String text) {
    var code = 'HTTP_$status';
    var message = '请求失败（$status）';
    try {
      final d = jsonDecode(text);
      if (d is Map && d['detail'] is Map) {
        code = (d['detail']['code'] ?? code).toString();
        message = (d['detail']['message'] ?? message).toString();
      } else if (d is Map && d['detail'] is String) {
        message = d['detail'] as String;
      }
    } catch (_) {
      // 非 JSON 错误体：保留默认文案
    }
    return ApiException(code, message, status);
  }

  /// 把 SSE 字节流切成一帧帧事件。
  ///
  /// 手写而不是用现成包：只要 `event:`/`data:` 两种行，额外依赖不值得
  /// （曾经为了加一个扫码功能引入 6.6MB 的 Google 依赖，不重复那个决定）。
  Stream<Map<String, dynamic>> _sseEvents(Stream<List<int>> stream) async* {
    var buf = '';
    // `.cast<List<int>>()` 不能省：dio 的 ResponseBody.stream 是
    // `Stream<Uint8List>`，而 `utf8.decoder` 要求输入类型严格是 `List<int>`，
    // 直接 transform 会在运行时抛 "Utf8Decoder is not a subtype of
    // StreamTransformer<Uint8List, String>"（泛型不变性）。
    await for (final chunk in stream.cast<List<int>>().transform(utf8.decoder)) {
      buf += chunk.replaceAll('\r\n', '\n');
      var idx = buf.indexOf('\n\n');
      while (idx >= 0) {
        final block = buf.substring(0, idx);
        buf = buf.substring(idx + 2);
        final ev = _sseEvent(block);
        if (ev != null) yield ev;
        idx = buf.indexOf('\n\n');
      }
    }
    // 结尾没有空行时的残留
    final tail = _sseEvent(buf);
    if (tail != null) yield tail;
  }

  Map<String, dynamic>? _sseEvent(String block) {
    String? event;
    final data = <String>[];
    for (final line in block.split('\n')) {
      if (line.isEmpty || line.startsWith(':')) continue; // 冒号是 SSE 注释（保活）
      if (line.startsWith('event:')) {
        event = line.substring(6).trim();
      } else if (line.startsWith('data:')) {
        data.add(line.substring(5).trim());
      }
    }
    if (event == null) return null;
    final raw = data.join('\n');
    Object? parsed;
    try {
      parsed = raw.isEmpty ? <String, dynamic>{} : jsonDecode(raw);
    } catch (_) {
      parsed = <String, dynamic>{'raw': raw};
    }
    return {
      'event': event,
      'data': parsed is Map<String, dynamic> ? parsed : {'value': parsed},
    };
  }

  // ── 内部 ──
  Future<Map<String, dynamic>> _ok(Response r,
      {bool authenticated = true}) async {
    final status = r.statusCode ?? 0;
    if (status >= 200 && status < 300) {
      return (r.data is Map<String, dynamic>)
          ? r.data as Map<String, dynamic>
          : {};
    }
    String code = 'HTTP_$status';
    String message = '请求失败（$status）';
    final d = r.data;
    if (d is Map && d['detail'] is Map) {
      code = (d['detail']['code'] ?? code).toString();
      message = (d['detail']['message'] ?? message).toString();
    } else if (d is Map && d['detail'] is String) {
      message = d['detail'] as String;
    }
    final sentAuthorization = r.requestOptions.headers['Authorization'];
    if (status == 401 &&
        authenticated &&
        _active &&
        sentAuthorization is String &&
        sentAuthorization == _dio.options.headers['Authorization']) {
      if (await clearSession(expectedAuthorization: sentAuthorization)) {
        onUnauthorized?.call();
      }
      message = '登录已过期，请重新登录';
    }
    throw ApiException(code, message, status);
  }

  static String _newKey() {
    final r = Random.secure();
    final parts = List.generate(4, (_) => r.nextInt(1 << 16).toRadixString(16));
    return 'idem-${DateTime.now().millisecondsSinceEpoch}-${parts.join()}';
  }

  /// 一个待提交任务使用一个键，超时重试必须复用。
  static String newRequestKey() => _newKey();
}

String friendlyError(Object error) {
  if (error is ApiException) {
    return switch (error.code) {
      'NO_FACE' => '未找到清晰的人脸，请正对镜头，露出额头和下巴后重拍。',
      'MULTIPLE_FACES' => '照片里有多张人脸，这一张不能用。请确保画面里只有你自己后重拍。',
      'REGION_TOO_SMALL' => '面部区域太小，请靠近一些并保持光线均匀。',
      'BAD_PASSWORD' || 'USER_NOT_FOUND' => '用户名或密码不正确，请检查后重试。',
      'INTERNAL' => '电脑暂时未能完成检测，请稍后重试。',
      _ => error.message,
    };
  }
  if (error is DioException) {
    if ([DioExceptionType.receiveTimeout, DioExceptionType.sendTimeout]
        .contains(error.type)) {
      return '等待电脑响应超时。检测可能已经保存，可查看记录，或使用本次照片重试。';
    }
    return '暂时连不上电脑。请确认处于同一 Wi-Fi，且电脑服务已启动。';
  }
  return '操作未完成，请稍后重试。';
}
