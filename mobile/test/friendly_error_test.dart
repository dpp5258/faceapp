import 'package:flutter_test/flutter_test.dart';
import 'package:faceapp_mobile/core/api_client.dart';

/// 多人照片的错误提示 — 对应后端 `MULTIPLE_FACES`。
///
/// 后端在 `services/assessment_service.py` 里对 `face_count > 1` 直接拒绝，
/// 返回 422 + `{code: MULTIPLE_FACES, message: ...}`。这里验证客户端
/// 把它翻译成一句用户能照着做的话，而不是把英文异常或状态码甩给用户。
void main() {
  group('friendlyError · 多人照片', () {
    test('MULTIPLE_FACES 显示「不能用」并提示重拍', () {
      final msg = friendlyError(
        ApiException('MULTIPLE_FACES', '照片里检测到 2 张人脸，这一张不能用。'),
      );
      expect(msg, contains('人脸'));
      expect(msg, contains('不能用'));
      expect(msg, contains('重拍'));
      // 不能把错误码或状态码漏给用户
      expect(msg, isNot(contains('MULTIPLE_FACES')));
    });

    test('未映射的错误码回落到服务端原文', () {
      final msg = friendlyError(ApiException('SOMETHING_NEW', '服务端说明'));
      expect(msg, '服务端说明');
    });

    test('多人提示与无人脸提示不能相同', () {
      final multi = friendlyError(ApiException('MULTIPLE_FACES', 'x'));
      final none = friendlyError(ApiException('NO_FACE', 'y'));
      expect(multi, isNot(none),
          reason: '两种情况的改法不同：多脸要清场，无脸要正对镜头');
    });
  });
}
