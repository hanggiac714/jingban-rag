# 开发与提交说明

使用Python 3.12。在修改后运行：

```powershell
python -m pip install -r requirements/showcase.txt
python deployment/showcase_tests.py
python deployment/repository_check.py
```

请提交最小可验证改动，修复问题时说明触发输入、预期行为和验证。新增模型实验需先冻结样本与版本，保存失败，勿覆盖历史成绩。不要把结构通过、来源存在和业务语义正确混为一项。

不要提交API Key、私有INI、真实用户数据、模型权重、数据库备份、运行日志或环境目录。配置示例使用空值或明确占位符。此项目不自动加载.env。

变更来源资料应保留URL、原文条件及核验状态；缺少依据时保留资料缺口，不修改production_ready绕过审核。

项目按LICENSE保留权利。提交第三方代码或资料前，应说明来源和使用条件，避免加入没有公开权限的内容。
