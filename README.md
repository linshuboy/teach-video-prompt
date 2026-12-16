# teach-video-prompt

一个用于生成中文 3D 讲题视频提示词的 Codex 技能。它按对应学段的课堂常用解法组织题目或知识点，默认生成 1.25 倍速、单条不超过 120 秒的可复制视频提示词。

## 一句话安装

```bash
npx skills add linshuboy/teach-video-prompt
```

如果要安装到全局环境，可以加上 `-g`。

安装后可用 `$teach-video-prompt` 调用。仓库中的技能目录由 `skills` CLI 自动发现，无需额外指定子路径。
