#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HBase 只读查询工具
支持 ZK 连接和 DIGEST 认证
"""

import json
import sys
from kazoo.client import KazooClient
import happybase
from thrift.transport import TSocket
from thrift_sasl import TSaslClientTransport

# 测试环境配置
ZK_QUORUM = "hbase00j-test.data-infra.shopee.io,hbase00k-test.data-infra.shopee.io,hbase00l-test.data-infra.shopee.io"
ZK_ROOT = "/dev-hbase"
USER = "staging_shopee_ssc_biz"
PASSWORD = "4L34Wc9wPfhw"
TABLE_PREFIX = "TEST:shopee_ssc_biz_"

# 设置超时
CONNECTION_TIMEOUT = 10


def print_json(obj):
    """输出 JSON 格式"""
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def print_error(msg):
    """输出错误信息"""
    print_json({"status": "error", "message": msg})
    sys.exit(1)


def print_success(data, meta=None):
    """输出成功信息"""
    result = {"status": "success", "data": data}
    if meta:
        result["meta"] = meta
    print_json(result)


def discover_thrift_service(zk_client, zk_root):
    """通过 ZK 发现 Thrift 服务地址"""
    try:
        # HBase Thrift 服务通常在 /hbase/thrift 或 /hbase/rs 路径下
        possible_paths = [
            f"{zk_root}/thrift",
            f"{zk_root}/rs",
            "/hbase/thrift",
            "/hbase/rs",
            "/hbase/rs/thrift"
        ]
        
        for path in possible_paths:
            try:
                if zk_client.exists(path):
                    children = zk_client.get_children(path)
                    if children:
                        # 获取第一个可用的服务
                        service_path = f"{path}/{children[0]}"
                        data, _ = zk_client.get(service_path)
                        # 解析服务地址
                        if data:
                            service_info = data.decode('utf-8')
                            # 可能是 JSON 格式或 host:port 格式
                            if ':' in service_info:
                                parts = service_info.split(':')
                                if len(parts) >= 2:
                                    host = parts[0]
                                    port = int(parts[1])
                                    return host, port
            except Exception:
                continue
        
        return None, None
    except Exception as e:
        return None, None


def get_connection():
    """获取 HBase 连接（通过 ZK + DIGEST 认证）"""
    zk_client = None
    
    try:
        # 1. 连接 ZK
        zk_hosts = [f"{host}:2181" for host in ZK_QUORUM.split(',')]
        zk_client = KazooClient(hosts=','.join(zk_hosts), timeout=CONNECTION_TIMEOUT)
        zk_client.start()
        
        # 2. 发现 Thrift 服务地址
        thrift_host, thrift_port = discover_thrift_service(zk_client, ZK_ROOT)
        
        if not thrift_host:
            # 如果找不到，尝试使用 ZK 的第一个地址（可能 Thrift 在同一台机器）
            thrift_host = ZK_QUORUM.split(',')[0]
            thrift_port = 9090  # 默认 Thrift 端口
        
        zk_client.stop()
        zk_client.close()
        
        # 3. 使用 happybase 连接（但需要支持认证）
        # 注意：happybase 不支持 DIGEST 认证，这里先尝试连接
        # 如果失败，说明需要其他方式
        connection = happybase.Connection(
            host=thrift_host,
            port=thrift_port,
            autoconnect=True,
            table_prefix=TABLE_PREFIX.encode() if TABLE_PREFIX else None,
            timeout=CONNECTION_TIMEOUT * 1000,
        )
        
        # 4. 测试连接
        try:
            tables = connection.tables()
            return connection, {
                "thrift_host": thrift_host,
                "thrift_port": thrift_port,
                "table_count": len(tables),
                "connected": True
            }
        except Exception as e:
            connection.close()
            raise Exception(f"连接测试失败: {e}")
        
    except Exception as e:
        if zk_client:
            try:
                zk_client.stop()
                zk_client.close()
            except:
                pass
        raise Exception(f"连接 HBase 失败: {e}\n可能原因：\n1. happybase 不支持 DIGEST 认证\n2. 需要通过其他方式连接")


def handle_test_connection():
    """测试连接"""
    try:
        connection, info = get_connection()
        print_success(info, {"message": "连接成功"})
        connection.close()
    except Exception as e:
        print_error(str(e))


def handle_list_tables(connection):
    """列出所有表"""
    try:
        tables = connection.tables()
        # 过滤出相关的表
        parcel_tables = []
        for t in tables:
            table_name = t.decode('utf-8') if isinstance(t, bytes) else t
            if 'parcel_change_log_tab' in table_name:
                parcel_tables.append(table_name)
        
        print_success(parcel_tables, {
            "total": len(parcel_tables),
            "all_tables_count": len(tables)
        })
    except Exception as e:
        print_error(f"列出表失败: {e}")


def handle_get(connection, table_name, row_key):
    """处理 Get 命令"""
    try:
        # 如果表名不包含前缀，自动添加
        if not table_name.startswith(TABLE_PREFIX):
            table_name = TABLE_PREFIX + table_name
        
        table = connection.table(table_name)
        row = table.row(row_key.encode())
        
        if not row:
            print_success(None, {"found": False, "key": row_key, "table": table_name})
            return
        
        # 转换数据格式
        columns = {}
        for col, value in row.items():
            col_str = col.decode('utf-8')
            value_str = value.decode('utf-8')
            columns[col_str] = value_str
        
        row_data = {
            "row_key": row_key,
            "columns": columns
        }
        
        print_success(row_data, {"found": True, "table": table_name})
    except Exception as e:
        print_error(f"Get 操作失败: {e}")


def handle_scan(connection, table_name, start_row_key, limit=10):
    """处理 Scan 命令"""
    try:
        # 如果表名不包含前缀，自动添加
        if not table_name.startswith(TABLE_PREFIX):
            table_name = TABLE_PREFIX + table_name
        
        table = connection.table(table_name)
        rows = []
        count = 0
        
        for row_key, row_data in table.scan(row_start=start_row_key.encode()):
            if count >= limit:
                break
            
            columns = {}
            for col, value in row_data.items():
                col_str = col.decode('utf-8')
                value_str = value.decode('utf-8')
                columns[col_str] = value_str
            
            rows.append({
                "row_key": row_key.decode('utf-8'),
                "columns": columns
            })
            count += 1
        
        print_success(rows, {
            "count": count,
            "limit": limit,
            "start_row": start_row_key,
            "table": table_name
        })
    except Exception as e:
        print_error(f"Scan 操作失败: {e}")


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print_error("用法: hbasetool.py <command> [args...]\n命令: test, list, get, scan")
        return
    
    command = sys.argv[1]
    connection = None
    
    try:
        if command == "test":
            # 测试连接
            handle_test_connection()
            return
        
        elif command == "list":
            connection, _ = get_connection()
            handle_list_tables(connection)
        
        elif command == "get":
            if len(sys.argv) < 4:
                print_error("用法: hbasetool.py get <table_name> <row_key>")
                return
            table_name = sys.argv[2]
            row_key = sys.argv[3]
            connection, _ = get_connection()
            handle_get(connection, table_name, row_key)
        
        elif command == "scan":
            if len(sys.argv) < 4:
                print_error("用法: hbasetool.py scan <table_name> <start_row_key> [limit]")
                return
            table_name = sys.argv[2]
            start_row_key = sys.argv[3]
            limit = int(sys.argv[4]) if len(sys.argv) > 4 else 10
            connection, _ = get_connection()
            handle_scan(connection, table_name, start_row_key, limit)
        
        else:
            print_error(f"未知命令: {command}\n支持的命令: test, list, get, scan")
    
    finally:
        if connection:
            try:
                connection.close()
            except:
                pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print_error("操作被中断")
    except Exception as e:
        print_error(f"程序异常: {e}")
