# HBase Tool

这是一个简单的 HBase 查询工具，用于连接到指定的 HBase 集群并执行只读查询（Get/Scan）。

## 版本说明

- **Go 版本**（推荐）：`parcel-service/cmd/hbasetool/main.go` - 使用项目现有的 HBase 客户端库，支持 ZK 连接和 DIGEST 认证
- **Python 版本**：`hbasetool.py` - 简化实现，但可能不支持认证（需要内网环境）

## Go 版本使用方法（推荐）

### 编译和运行

```bash
cd parcel-service
go run cmd/hbasetool/main.go <command> [args...]
```

### 命令说明

#### 1. 测试连接
```bash
go run cmd/hbasetool/main.go test
```
测试 HBase 连接是否成功建立。

#### 2. 列出表
```bash
go run cmd/hbasetool/main.go list
```
列出所有 `parcel_change_log_tab` 相关的表。

#### 3. 获取单行数据 (Get)
```bash
go run cmd/hbasetool/main.go get <table_name> <row_key>
```
示例：
```bash
go run cmd/hbasetool/main.go get parcel_change_log_tab_id_test 2000000012345
```

#### 4. 扫描数据 (Scan)
```bash
go run cmd/hbasetool/main.go scan <table_name> <start_row_key> [limit]
```
示例：
```bash
go run cmd/hbasetool/main.go scan parcel_change_log_tab_id_test 2000000012345 5
```

## Python 版本使用方法

### 安装依赖

```bash
pip install -r requirements.txt
```

## 使用方法

### 0. 列出所有表 (List)
```bash
python3 hbasetool.py list
```
列出所有 `parcel_change_log_tab` 相关的表。

### 1. 获取单行数据 (Get)
```bash
python3 hbasetool.py get <table_name> <row_key>
```
示例：
```bash
# 表名会自动添加前缀，可以直接用短表名
python3 hbasetool.py get parcel_change_log_tab_id_test 2000000012345

# 或者使用完整表名
python3 hbasetool.py get TEST:shopee_ssc_biz_parcel_change_log_tab_id_test 2000000012345
```

### 2. 扫描数据 (Scan)
```bash
python3 hbasetool.py scan <table_name> <start_row_key> [limit]
```
示例：
```bash
python3 hbasetool.py scan parcel_change_log_tab_id_test 2000000012345 5
```

## HBase 表结构说明

### 表名格式
- **基础表名**: `parcel_change_log_tab_{cid}`
  - `{cid}` 是站点代码，如 `id`（印尼）、`sg`（新加坡）等
- **测试环境**: `parcel_change_log_tab_{cid}_test`
- **完整表名**: `{TABLE_PREFIX}parcel_change_log_tab_{cid}_test`
  - 例如：`TEST:shopee_ssc_biz_parcel_change_log_tab_id_test`

### 表前缀
- 测试环境表前缀：`TEST:shopee_ssc_biz_`
- 工具会自动处理表前缀，可以直接使用短表名

## 配置信息
工具内部已硬编码以下配置（测试环境）：
- **ZK Quorum**: `hbase00j-test.data-infra.shopee.io,hbase00k-test.data-infra.shopee.io,hbase00l-test.data-infra.shopee.io`
- **ZK Root**: `/dev-hbase`
- **User**: `staging_shopee_ssc_biz`
- **Password**: `4L34Wc9wPfhw`
- **Auth**: `DIGEST`
- **Table Prefix**: `TEST:shopee_ssc_biz_`

## 输出格式
所有输出均为 JSON 格式，便于 AI 解析：

**成功示例**：
```json
{
  "status": "success",
  "data": {
    "row_key": "2000000012345",
    "columns": {
      "c:id": "12345",
      "c:parcel_id": "2000000012345",
      "c:detail": "{\"key\":\"value\"}"
    }
  },
  "meta": {
    "found": true,
    "table": "TEST:shopee_ssc_biz_parcel_change_log_tab_id_test"
  }
}
```

**错误示例**：
```json
{
  "status": "error",
  "message": "错误信息"
}
```

## 注意事项
- 本工具为**只读**，不包含 Put/Delete 操作。
- 使用 `happybase` 库，最简单的 Python HBase 客户端。
- **连接问题**：如果连接卡住或失败，可能是：
  1. Thrift 服务端口不是 9090（需要通过 ZK 发现实际端口）
  2. `happybase` 不支持 DIGEST 认证（可能需要使用其他库）
  3. 网络不通或防火墙限制
- **建议**：如果连接失败，可能需要：
  - 使用支持 DIGEST 认证的 Python HBase 客户端
  - 或者通过 SSH 隧道连接到 HBase 集群
  - 或者在有网络访问权限的服务器上运行

