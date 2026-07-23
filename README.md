# LFP Battery RUL Project

本项目使用 Data Lake 中的 SNL 18650 LFP（磷酸铁锂）电池老化数据进行 RUL
数据处理与建模。

## 目录

- `notebooks/`：数据探索与建模 notebook
- `src/`：数据处理及模型代码
- `outputs/`：图表、模型和结果输出
- `models/`：dbt 数据模型与 schema tests
- `tests/`：项目级 dbt 数据测试

## 数据类型

- `*_cycle_data.csv`：逐循环汇总数据
- `*_timeseries.csv`：充放电过程时序数据

文件名格式：

```text
SNL_18650_LFP_<温度>_<SOC范围>_<充电倍率>-<放电倍率>_<样本>_<数据类型>.csv
```

例如 `SNL_18650_LFP_25C_0-100_0.5-1C_a_cycle_data.csv` 表示 25°C、0–100% SOC、0.5C 充电、1C 放电的样本 a。

## 数据概况

- 温度：15°C、25°C、35°C
- SOC 范围：0–100%、20–80%、40–60%
- 充电倍率：0.5C
- 放电倍率：0.5C、1C、2C、3C

数据统一存放在项目外的 Data Lake：

- `../data_lake/raw/battery_lfp/`：60 个不可变原始 CSV
- `../data_lake/metadata/battery_lfp/manifest.csv`：实验条件与文件清单
- `../data_lake/raw_parquet/battery_lfp/`：dbt 生成的 Parquet

LFP 项目目录不保留这些数据的副本。原始来源归档为
`../Battery Archive Data/SNL LFP.zip`。

## dbt + DuckDB + Parquet

项目使用 `dbt-duckdb` 从项目外的 Data Lake 读取不可变 CSV，并生成无损的
Parquet 数据：

```text
../data_lake/raw/battery_lfp/*.csv
    -> dbt-duckdb
    -> ../data_lake/raw_parquet/battery_lfp/*.parquet
```

要求 Python 3.10 或以上；推荐使用 Python 3.11：

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
dbt debug --profiles-dir .
dbt build --profiles-dir .
```

如果 Data Lake 不在项目的相邻目录，通过环境变量指定：

```bash
export DATA_LAKE_ROOT="/absolute/path/to/data_lake"
dbt build --profiles-dir .
```

dbt 会生成：

- `battery_metadata.parquet`
- `battery_cycles.parquet`
- `battery_timeseries.parquet`

这三个 raw Parquet 模型不删除重复行、不填补空值，只负责标准化类型、列名和
数据来源字段。

### battery_id

`battery_id` 是项目内固定的规范主键，不需要人工逐行插入：

- metadata：在 `manifest.csv` 中固定为 `LFP_SNL_0001`–`LFP_SNL_0030`
- cycles/timeseries：先从文件名提取原始 ID，再通过 manifest 映射到规范 ID
- `source_battery_id`：始终保留 Battery Archive 原始实验编号

例如：

```text
LFP_SNL_0006
<-> SNL_18650_LFP_25C_0-100_0.5-1C_a
```

dbt tests 会验证每条 cycle/timeseries 记录的 `battery_id` 都能关联到
`battery_metadata`。已分配的编号不能因排序或重新运行而改变；新增电池应在
manifest 末尾继续使用下一个未占用编号。

## 旧版 DuckDB 导入方式

在项目根目录运行：

```bash
python3 -m pip install -r requirements.txt
python3 src/import_to_duckdb.py
```

`src/import_to_duckdb.py` 保留作为旧版导入与交叉验证工具。脚本默认读取
`DATA_LAKE_ROOT`（未设置时为 `../data_lake`），并重新构建已忽略的
`target/legacy_lfp_battery.duckdb`，其中包括：

- `raw.battery_metadata`：30 组实验及测试条件
- `raw.battery_cycles`：逐循环汇总数据
- `raw.battery_timeseries`：完整时序测量数据
- `battery_import_summary`：每组实验的导入摘要视图

Python 查询示例：

```python
import duckdb

con = duckdb.connect("target/legacy_lfp_battery.duckdb", read_only=True)
print(con.sql("SELECT * FROM battery_import_summary").df())
```
