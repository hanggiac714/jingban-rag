# 上传 GitHub

只上传这个独立目录的内容，不上传原开发工作区。它已排除私有配置、原始模型调用日志、权重、缓存及旧Git历史。

## 仓库建议

仓库名称：jingban-rag。

简介：北京证件办事 RAG 助手，支持条件澄清、混合检索、来源引用、会话恢复与开发评测。

可用topics：rag、fastapi、milvus、bge-m3、mysql、llm、python。

本项目公开供展示与审阅，代码按LICENSE保留权利。GitHub创建仓库时不要自动选择MIT等另一个许可证，也不需要重复生成README。第三方模型和资料归各自权利人，见NOTICE及SOURCES。

## 本地验证

```powershell
python -m pip install -r requirements/showcase.txt
python -m pip check
python deployment/showcase_tests.py
python deployment/repository_check.py
```

requirements/showcase-lock.txt另存本机全新环境验证后的传递依赖版本。GitHub Actions使用showcase.txt安装，并在远程重新验证；配置存在不代表远程已执行成功。

## 上传方式

可以在自己的GitHub创建空仓库，再在网页选择Upload files，上传本目录的内容。注意连同.github/workflows/checks.yml一起上传；不是将整个ZIP作为唯一源码文件上传。

也可以在本目录执行以下命令，把占位地址换成你刚创建的仓库地址：

```powershell
git init
git add .
git status --short
git commit -m "Prepare Jingban RAG portfolio project"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/jingban-rag.git
git push -u origin main
```

git add前请确认没有添加新的私有配置或真实用户数据。本目录未初始化Git或配置远程，以上命令需要在你自己的账户下执行。

## 上传后

查看README图片和文档链接是否可打开，等待Actions任务完成。简历填写仓库URL。首次介绍可从docs/问答回放_四类业务.html开始，说明这是历史真实记录；真实在线问答按运行文档准备独立服务。

项目没有正式办事资格审批、生产SLA或独立总体准确率。评测数字须连同历史开发样本范围说明，不能改写成生产准确率。
