package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"strconv"

	sscgohbase "git.garena.com/shopee/bg-logistics/go/ssc-gohbase"
)

// Config derived from user input
const (
	ZkQuorum = "hbase937.prod.data-infra.shopee.io,hbase938.prod.data-infra.shopee.io,hbase939.prod.data-infra.shopee.io"
	ZkRoot   = "/shopee-hbase"
	Auth     = "DIGEST"
	User     = "shopee_ssc_biz"
	Password = "Zha0AY0DsBjL"
)

// AIResponse Standard wrapper for AI-friendly output
type AIResponse struct {
	Status  string      `json:"status"`            // "success" or "error"
	Message string      `json:"message,omitempty"` // Error message or details
	Data    interface{} `json:"data,omitempty"`    // The actual result
	Meta    interface{} `json:"meta,omitempty"`    // Metadata (count, scan info etc.)
}

// RowData Simplified representation of an HBase row
type RowData struct {
	RowKey  string            `json:"row_key"`
	Columns map[string]string `json:"columns"`
}

func main() {
	// Ensure JSON output even on panic/exit
	defer func() {
		if r := recover(); r != nil {
			printError(fmt.Sprintf("Panic: %v", r))
		}
	}()

	if len(os.Args) < 2 {
		printError("Usage: hbasetool <command> [args...]")
		return
	}

	command := os.Args[1]
	ctx := context.Background()

	// Initialize Client
	var opts []sscgohbase.Option
	if Auth != "" {
		opts = append(opts, sscgohbase.Auth(Auth))
	}
	if User != "" {
		opts = append(opts, sscgohbase.EffectiveUser(User))
	}
	if Password != "" {
		opts = append(opts, sscgohbase.Password(Password))
	}
	opts = append(opts, sscgohbase.ZookeeperRoot(ZkRoot))

	// Note: Client creation might log to stderr, we can't easily suppress it without redirecting FDs,
	// but we will keep our JSON output on Stdout.
	client := sscgohbase.NewClient(ZkQuorum, opts...)

	switch command {
	case "get":
		handleGet(ctx, client)
	case "scan":
		handleScan(ctx, client)
	default:
		printError(fmt.Sprintf("Unknown command: %s", command))
	}
}

func handleGet(ctx context.Context, client sscgohbase.Client) {
	if len(os.Args) < 4 {
		printError("Usage: hbasetool get <table_name> <row_key>")
		return
	}
	table := os.Args[2]
	rowKey := os.Args[3]

	get, err := sscgohbase.NewGetStr(ctx, table, rowKey)
	if err != nil {
		printError(fmt.Sprintf("Failed to create Get request: %v", err))
		return
	}

	res, err := client.Get(get)
	if err != nil {
		printError(fmt.Sprintf("HBase Get failed: %v", err))
		return
	}

	if res == nil || len(res.Cells) == 0 {
		printSuccess(nil, map[string]interface{}{"found": false, "key": rowKey})
		return
	}

	rowData := parseResult(res)
	printSuccess(rowData, map[string]interface{}{"found": true})
}

func handleScan(ctx context.Context, client sscgohbase.Client) {
	if len(os.Args) < 4 {
		printError("Usage: hbasetool scan <table_name> <start_row_key> [limit]")
		return
	}
	table := os.Args[2]
	startRow := os.Args[3]
	limit := 10
	if len(os.Args) > 4 {
		l, err := strconv.Atoi(os.Args[4])
		if err == nil && l > 0 {
			limit = l
		}
	}

	scan, err := sscgohbase.NewScanStr(ctx, table, sscgohbase.StartRow([]byte(startRow)))
	if err != nil {
		printError(fmt.Sprintf("Failed to create Scan request: %v", err))
		return
	}

	scanner := client.Scan(scan)
	var rows []RowData
	count := 0

	for {
		res, err := scanner.Next()
		if err == io.EOF {
			break
		}
		if err != nil {
			printError(fmt.Sprintf("Error during scan iteration: %v", err))
			return
		}

		rows = append(rows, parseResult(res))
		count++
		if count >= limit {
			break
		}
	}

	printSuccess(rows, map[string]interface{}{
		"count":     count,
		"limit":     limit,
		"start_row": startRow,
		"table":     table,
	})
}

func parseResult(res *sscgohbase.Result) RowData {
	row := RowData{
		RowKey:  string(res.Row),
		Columns: make(map[string]string),
	}
	for _, cell := range res.Cells {
		// Key format: "Family:Qualifier"
		key := fmt.Sprintf("%s:%s", string(cell.Family), string(cell.Qualifier))
		row.Columns[key] = string(cell.Value)
	}
	return row
}

func printSuccess(data interface{}, meta interface{}) {
	resp := AIResponse{
		Status: "success",
		Data:   data,
		Meta:   meta,
	}
	printJSON(resp)
}

func printError(msg string) {
	resp := AIResponse{
		Status:  "error",
		Message: msg,
	}
	printJSON(resp)
	os.Exit(1)
}

func printJSON(v interface{}) {
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ") // Pretty print for easier reading by humans too, harmless for AI
	if err := enc.Encode(v); err != nil {
		fmt.Printf(`{"status":"error","message":"JSON encode failed: %v"}`, err)
	}
}
