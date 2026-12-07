# 留白 · 个人博客

一个极简、安静、以文字为中心的个人博客。纯静态生成，无广告、无追踪、无第三方字体依赖，可直接部署到 GitHub Pages。

![留白 · 社交预览](static/og.png)

## 在线访问

> **https://zhaojunwen-baimu.github.io/**

## 本地预览

需要 Python 3.10 及以上版本。

```bash
python -m pip install -r requirements.txt
python build.py
python -m http.server 8000
```

然后打开 <http://localhost:8000>。

## 写一篇新文章

在 `content/posts/` 里新建一个 `.md` 文件，例如 `a-walk-in-autumn.md`：

```markdown
---
title: 秋天的一次散步
date: "2026-12-01"
category: 随笔
tags: [散步, 季节]
summary: 一句话介绍这篇文章，会显示在列表和搜索结果里。
---

正文从这里开始。

## 一个小标题

支持 Markdown 的常见语法。
```

然后重新运行 `python build.py` 即可。

## 修改站点信息

编辑根目录的 `site.json`：站名、作者、简介、GitHub 链接、头像等都在这里。修改后重新构建。

## 目录结构

```text
.
├── content/posts/      # Markdown 文章
├── templates/          # 页面模板
├── static/             # 样式、脚本、头像、社交预览图
├── build.py            # 静态站点生成器
├── site.json           # 站点配置
├── index.html          # 生成的首页
├── archive.html        # 生成的归档页
├── about.html          # 生成的关于页
├── posts/              # 生成的文章页
├── feed.xml            # 生成的 RSS
├── sitemap.xml         # 生成的站点地图
└── search-index.json   # 生成的搜索索引
```

## 设计说明

- 以宋体/衬线字体承担标题，以系统无衬线字体承担正文。
- 米白纸张底色 + 陶土红点缀，支持深色模式。
- 响应式布局，适配手机与桌面。
- 搜索支持 `/` 或 `Ctrl/Cmd + K` 快捷键。
- 支持 `prefers-reduced-motion`，尊重系统的减弱动态效果设置。
- 无外部字体、无分析脚本、无 Cookie。

## 部署到 GitHub Pages

网站是纯静态文件，`main` 分支根目录即可直接发布。若使用 GitHub CLI：

```bash
gh auth login
gh repo create zhaojunwen-baimu.github.io --public --source=. --remote=origin --push
gh api -X POST repos/zhaojunwen-baimu/zhaojunwen-baimu.github.io/pages -f source[branch]=main -f source[path]=/
```

也可以直接在 GitHub 仓库的 **Settings → Pages** 中选择 **Deploy from a branch**，分支选 `main`，目录选 `/ (root)`。

## 版权

文字与插画版权归作者所有。页面代码可自由参考和修改。
