# Member A — Report, figures and reproducible code

**ZHANG Shizhuo · LSGI3245 Group 1**

本目录集中保存 Member A 的两道额外研究问题、英文报告、论文风格配图、SQL 和可复现 Python 代码。数据与小组的 781 条设施固定快照一致。

## 快速查看

- [完整英文报告（6 页 PDF）](Member_A_Report.pdf)
- [绘图与独立核验代码](code/)
- [两道问题的 SQL](sql/)
- [输入数据和 SQL 结果](source_data/)
- [矢量 PDF](pdf/) · [300 dpi PNG](png/) · [可编辑 SVG](svg/)
- [数值核验记录](verification/data_validation.json)

![Four Member A figures](Figure_overview.png)

## 研究问题与主要结果

**RQ1：香港 18 区的八类设施组合有多丰富、多均衡？哪些类型缺失或占主导？**

使用 `ST_Covers` 严格分区，在完整的 18×8 类型表上计算 Shannon 熵、标准化多样性 `D = H / ln(8)` 和有效类型数 `exp(H)`。781 条记录中 779 条进入区级分析；两条未匹配的海滨公园记录保留在输入和异常清单中。

- Sha Tin：`D = 0.920917`，最高；Wan Chai 和 Sai Kung 紧随其后。
- Kowloon City：`D = 0.675373`，最低；30/51 条为篮球记录，占 58.82%。
- 11 个区包含全部八类，5 个区有七类，2 个区有六类。

**RQ2：羽毛球记录附近是否存在篮球记录？反方向是否相同，500/800 m 阈值如何影响结果？**

对 116 条羽毛球和 306 条篮球记录分别寻找最近异类记录，使用 WGS 84 椭球面距离，目标不限行政区。

| 起点 → 最近异类 | 起点数 | ≤500 m | ≤800 m |
| --- | ---: | ---: | ---: |
| 羽毛球 → 篮球 | 116 | 110（94.83%） | 112（96.55%） |
| 篮球 → 羽毛球 | 306 | 205（66.99%） | 248（81.05%） |

58 条篮球记录距离最近羽毛球记录超过 800 m；Fig04 展示这些起点的位置和区级数量。阈值是本分析的比较情景。结果描述设施记录之间的邻近关系，不等于居民步行可达性、人口覆盖或容量。相同坐标可能源于共享场馆或地理编码。

## 文件与代码

| 路径 | 用途 |
| --- | --- |
| `code/make_figures.py` | 生成四张图、总览及图形样式审查记录 |
| `code/verify_analysis.py` | 独立核验全部 18 区摘要、144 个类型格和 422 条最近关系 |
| `code/reference_q1.py` | Shapely 分区、多样性与零计数参考实现 |
| `code/reference_q2.py` | pyproj.Geod 最近异类距离与阈值比例参考实现 |
| `code/nature_style.py` | 图中文字在最终放置尺寸下的字号检查工具 |
| `sql/01_district_facility_diversity.sql` | RQ1 的 PostGIS 查询 |
| `sql/02_court_complementarity.sql` | RQ2 的 PostGIS 查询 |
| `source_data/` | 两个原始输入 CSV、SQL 导出结果及 Fig04 派生表 |
| `main.tex`, `report_body.tex`, `references.tex` | 可用 XeLaTeX/tectonic 编译的报告源文件 |

## 本地运行

Python 3.10 或更新版本；绘图需要已安装 **Arial** 字体。现成的 PDF/PNG/SVG 可直接使用。

在此目录中运行：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 code/verify_analysis.py
python3 code/make_figures.py
```

Windows 可用 `.venv\Scripts\activate` 激活环境。独立数值核验不依赖绘图字体，也不需要连接数据库。

`verify_analysis.py` 将核验结果写入 `verification/data_validation.json`。`make_figures.py` 在 `pdf/`、`png/`、`svg/` 中重建四张图，同时更新两张 Fig04 派生表、总览、输入校验值和图形审查记录。原始设施与边界 CSV 不被修改。

SQL 面向已经创建 `public.facilities` 和 `public.hk_admin` 的组内 PostGIS 数据库，需有匹配字段及 EPSG:4326 几何。它们是分析查询，**不是独立数据库安装或数据加载脚本**。若设施 ID 与固定快照的一基行序不同，不应直接以 ID 对比两套输出。

## 编译报告

将本目录文件上传至 Overleaf，选择 **XeLaTeX**，主文件为 `main.tex`。也可在本地安装 tectonic 后执行：

```bash
tectonic main.tex
```

编译结果为 `main.pdf`；发布的预览文件为 `Member_A_Report.pdf`。图件为矢量 PDF，原宽度 180 mm，报告中按 174 mm 放置。

## 数据来源与核验

- 原始项目快照：[commit 452698b](https://github.com/Claire0712/LSGI3245/tree/452698bf0bf9bebe8203e093ee84c9cb3f34f9dc)，取回日期 2026-11-30。它是固定研究快照，不是实时设施普查。
- 来源与原始文件 SHA-256：[SOURCE_MANIFEST.json](source_data/SOURCE_MANIFEST.json)。本分析不用人口分母，因此未附 census 表。
- Sha Tin 边界含自交，按 `make_valid` 修复；独立核验确认分区结果未改变。
- 独立核验覆盖 18 个区、144 个类型格和 422 条有向最近关系，最大距离差约 `7.01e-9 m`。Shapely/pyproj 与 PostGIS 可共享底层几何算法。
- [PACKAGE_SHA256.json](PACKAGE_SHA256.json) 记录本次发布文件校验值；重新生成图件后，PDF 时间元数据等可能导致字节校验值变化。

## 配色与参考文献

浅蓝 `#AACDEB`、珊瑚 `#FB9587` 参考本地保存的 Nature Communications 论文（DOI `10.1038/s41467-025-60264-9`）Fig.2 原始嵌入图像的采样色。蓝色线条 `#416DB5` 与深蓝 `#284976` 参考 AlphaEarth 论文 Fig.S16；深珊瑚描边和单调蓝色热图为本报告的可读性适配。配色参考不构成分析依据，未复制文献图像或外部地图底图。

分析文献已在报告中引用：

1. [Shannon (1948)](https://doi.org/10.1002/j.1538-7305.1948.tb01338.x)：熵与均匀分布最大值。
2. [Hill (1973)](https://doi.org/10.2307/1934352)：有效类别数的统一框架。
3. [Jost (2006)](https://doi.org/10.1111/j.2006.0030-1299.14714.x)：`exp(H)` 的多样性解释。
4. [Geurs & van Wee (2004)](https://doi.org/10.1016/j.jtrangeo.2003.10.005)：可达性指标及解释边界。
5. [Xiao et al. (2022)](https://doi.org/10.1007/s12061-022-09436-4)：东莞体育设施的多偏好 Gaussian 2SFCA 研究，作为主题比较；本项目未实施该模型。
