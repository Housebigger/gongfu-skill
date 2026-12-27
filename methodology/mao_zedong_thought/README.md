# mao_zedong_thought/ — 毛泽东思想

毛泽东思想是马克思主义中国化的伟大成果。本目录存放毛泽东原著（原料库）及其当代转译（启发库）。

## 结构

```
mao_zedong_thought/
├── reference/          原料库（229 篇原文，001—229 编号连续覆盖）
└── inspiration/        启发库（1554 篇当代转译 × 7 主题）
    ├── inspiration_on_educational_undertakings/   教育与成长（213 篇）
    ├── inspiration_on_embedded_coding/            嵌入式开发方法论（204 篇）
    ├── inspiration_on_making_money/               副业与变现（219 篇）
    ├── inspiration_on_running_a_company/          经营管理（228 篇）
    ├── inspiration_on_software_development/       软件工程方法论（227 篇）
    ├── inspiration_on_stock_investing/            投资与理财（220 篇）
    └── inspiration_on_today_life/                 职场与生活（240 个文件：229 篇逐篇转译 + 7 篇「寒冬重读」主题系列 + 4 个导航文件）
```

原文来源对照 marxists.org 毛泽东著作目录，001—229 已连续覆盖。

**引擎接入**：工具卡片蒸馏进 `skills/data/methodology-tools.yaml`；启发库（1554 篇）由引擎**实时检索**（见 `engine/router.py` 的 `get_mao_inspiration`，带模块级缓存，仅首次读盘）；「寒冬重读」系列另蒸馏成寒冬打法卡片 `skills/data/hard-times-tools.yaml`，用户话里带裁员 / 失业 / 降薪 / 关店等处境线索时注入。
