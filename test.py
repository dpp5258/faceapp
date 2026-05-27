import sys
import os

# 导入安全日志模型
from models.security_logs_model import SecurityLogModel

# ==============================================
# 测试 1：模拟写入操作日志
# ==============================================
print("=== 测试：写入安全日志 ===")

# 模拟用户 test_user1 (假设 ID=1) 成功登录
SecurityLogModel.create_log(
    user_id=1,
    log_type="LOGIN_SUCCESS",
    details="用户 test_user1 通过人脸验证登录成功"
)
print("✅ 记录：用户登录成功")

# 模拟某次失败的登录尝试
SecurityLogModel.create_log(
    user_id=1,
    log_type="LOGIN_FAILED",
    details="密码输入错误，尝试第 2 次"
)
print("✅ 记录：登录失败尝试")

# 模拟一次异常操作（如防窥触发）
SecurityLogModel.create_log(
    user_id=1,
    log_type="SECURITY_WARNING",
    details="检测到屏幕前出现非本人人脸，触发防窥警告"
)
print("✅ 记录：安全警告触发")

# ==============================================
# 测试 2：查询全站所有日志
# ==============================================
print("\n=== 测试：查询全站安全日志 ===")
all_logs = SecurityLogModel.get_all_logs()
for log in all_logs:
    print(f"[{log[4]}] 用户ID:{log[1]} | 类型:{log[2]} | 详情:{log[3]}")

# ==============================================
# 测试 3：查询特定用户的行为日志
# ==============================================
print("\n=== 测试：查询用户 ID=1 的行为轨迹 ===")
user_logs = SecurityLogModel.get_logs_by_user(user_id=1)
if user_logs:
    for log in user_logs:
        print(f"时间: {log[4]} -> {log[2]}: {log[3]}")
else:
    print("❌ 该用户暂无日志记录")

print("\n✅ 安全日志模块测试完成！")