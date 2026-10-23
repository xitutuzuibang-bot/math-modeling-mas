# 大文件与列式数据管线

触发：原始表可能超过可用内存、需要反复扫描，或逐行ID集合可能过大。data先读本地polars技能；verifier独立核对小样本与全量行数。安装 `requirements-big-data.txt`，原始数据始终只读。

1. 明确字段顺序和类型，参照 `templates/big-data-schema.json`。ID用str保留前导零；仅空字符串映射为null，NA等标记须按题意明确处理；不猜测类型、不自动填充或删除异常。
2. 执行 `python tools/big_data.py ingest <原始CSV> <新数据目录> --schema <类型JSON> --batch-rows 50000 --max-batch-bytes 33554432`。严格UTF-8 CSV解析，生成Zstd Parquet分片，记录逐片哈希/行数、源文件哈希、配置与代码哈希。源文件变化、非有限数、错列、过大单行会阻断完成状态。
3. 中断后原参数加 `--resume`，只接受同源/同配置/同代码，验证已提交分片后恢复。以原子更新manifest为提交点；未提交的同名分片会在恢复时重写。按CSV记录重扫跳过已提交行，支持引号内换行；恢复时间仍随已读前缀增长。
4. 执行 `python tools/big_data.py audit <数据目录> --key row_id --group entity_id --partition partition`。SQLite磁盘索引进行跨分片精确ID去重与严格实体隔离检查，同时统计空值；省略group时只核对ID。没有全量Python ID集合，SQLite缓存约8 MiB；仍需足够磁盘空间。报告passed只表示此审查范围通过，不等于时间边界、目标代理、标签区间等全部ML泄漏审查通过。
5. 执行 `python tools/big_data.py aggregate <数据目录> <新结果.parquet> --value value --by partition`。Polars惰性扫描只投影需要的列，streaming分组直接写盘；输出sum、nonnull_count和rows，避免全空组的sum=0被误当有观测。高基数分组、排序、连接可能需要大量状态，不能把streaming当成所有操作都有固定内存上限。
6. data交付manifest、类型字典、审计、变换与性能记录；verifier用独立小样本/解析统计核对数值及空值语义，再将这些文件登记到result-index依赖。分片或原始输入变化后重新验收。

批量行数与估算字节约束限制应用批次；Python对象、Polars和压缩缓冲有额外开销，不是操作系统硬内存限制。当前版本逐分片验证也会读入一片，须选择适合机器的分片规模。CSV读取器对超大字段有自身限制，失败时保留incomplete，不静默截断。XLSX大表导出预检现为常量附加内存，最终仍受Excel行列上限约束。

主工作流在数据审计阶段调用本支线。监督学习仍须遵守 `workflows/ml-data.md` 的划分、折内拟合及语义审查；现有小表ml-audit不自动适配Parquet，也不得为运行它把超大数据重新整表装入内存。大文件支线的结构检查不能冒充整个ML支线通过。

复现实测：`python benchmarks/run_big_data.py <全新目录> --rows 1000000`。合成基准与实际赛题分别登记；未运行的百GB或多机能力不作性能承诺。
