# Báo cáo Công việc TV2 — Dữ liệu giả, Tool Contract & MCP Server

Phạm vi: `F2-tools`, `F4`, tool ghi hoàn tiền cho `F7`, và `F9` (nâng cao). Nhánh: `feat/kien/tools-mcp`.

Các hàm giữ đúng chữ ký trong [KeHoachPhanChiaCongViec.md](KeHoachPhanChiaCongViec.md) mục 4.3. Ngoài file của TV2, chỉ có `requirements.txt` (phiên bản `mcp`) và `README.md` được sửa.

## 1. Việc các bạn cần biết khi ghép

**TV4 (workflow hoàn tiền, eval)**
- Trong workflow, import hàm thật: `from src.tools import execute_refund_or_return`. **Không** lấy từ `TOOL_REGISTRY`: mục đó là chốt chặn luôn từ chối, vì model gọi được mọi thứ trong registry và có thể bị prompt injection ép gọi hoàn tiền.
- `action` nhận `"refund"` hoặc `"exchange"` (cùng quy ước với `verify_return.py`). `exchange` phải có `amount_vnd=0`.
- Hàm ghi **không** xét điều kiện dựa trên lý do. Đơn giảm trên 50% (như `SV1014`) chỉ được đổi khi có lỗi sản xuất, nên workflow phải chạy `verify_return.py` trước khi trình người duyệt.
- Mỗi đơn chỉ ghi được một giao dịch. Vì eval chạy `k ≥ 3`, mỗi lượt nên dùng một bản sao dữ liệu mới qua `HELPDESK_DATA_DIR`, nếu không lượt thứ hai sẽ bị từ chối do trùng.

**TV1 (agent)**
- `default_dependencies()` tự nhận `TOOL_REGISTRY` và `TOOL_SCHEMAS`, không cần sửa gì.
- Cờ `USE_MCP` hiện chỉ chuyển `lookup_order`. Muốn chuyển cả tra tồn kho thì thêm `registry["check_inventory"] = check_inventory_via_mcp` (hàm đã có trong `src/mcp_client.py`).
- Prompt gửi model chưa chứa `customer_id` của phiên. Model đang lấy mã khách từ kết quả `lookup_order`, không có thì ghi `KHACH_LE`. Nếu đưa `customer_id` vào prompt thì ticket sẽ gắn đúng khách hơn.

**TV3 (skill, RAG)**
- `lookup_order` trả đủ các field `verify_return.py` cần: `status`, `delivered_days_ago`, `delivered_date`, `discount_percent`.
- Trên Windows, `tests/test_tv3_rag_skill_verifier.py` lỗi ở bước chạy `verify_return.py` vì console không in được tiếng Việt. Thêm `sys.stdout.reconfigure(encoding="utf-8")` vào đầu `_main()` là hết. Lỗi có sẵn trên nhánh TV3, chạy với `PYTHONUTF8=1` thì test qua.

**Cả nhóm**: chạy lại `pip install -r requirements.txt`. Từ bản 2.x, thư viện `mcp` đổi `FastMCP` thành `MCPServer`, nên repo ghim `mcp>=2.0.0,<3`.

## 2. Dữ liệu giả

- `data/inventory.json`: 14 sản phẩm, 100 biến thể size/màu, có biến thể hết hàng.
- `data/orders.json`: 22 đơn `SV1001`–`SV1022`, đủ 5 trạng thái. Tên khách và SĐT đầu `0900` đều là giả.
- Ngày lưu dạng tương đối (`delivered_days_ago`), ngày cụ thể được tính lúc tra. Nhờ vậy đơn "giao 3 ngày trước" vẫn còn hạn đổi trả vào hôm chấm bài.

Đơn gợi ý cho demo và eval:

| Đơn | Tình huống |
|---|---|
| `SV1001` | Đang giao |
| `SV1002` | Giao 3 ngày, muốn đổi size; quần jean L xanh đậm đang hết hàng |
| `SV1003` | Đang đóng gói, còn huỷ được |
| `SV1005` | Giao 2 ngày, hợp để demo hoàn tiền do lỗi (459.000đ) |
| `SV1007`, `SV1008` | Giao đúng 7 ngày (còn hạn) và 8 ngày (hết hạn) |
| `SV1010` | Giao 12 ngày, quá hạn |
| `SV1014` | Giảm giá 60%, không được đổi theo nhu cầu cá nhân |
| SĐT `0900123456` | Một khách có hai đơn |

## 3. Tool Contract

Mỗi tool có đủ 4 phần: mô tả (dùng khi nào, không dùng khi nào, có ghi dữ liệu không), schema đầu vào, dạng kết quả, và lỗi kèm cách sửa. Schema gửi cho model được sinh từ chính Pydantic model dùng để validate, nên hai bên không thể lệch nhau.

| Tool | Mức | Điểm đáng chú ý |
|---|:-:|---|
| `lookup_order` | 0 | Mã đơn trả một đơn, SĐT trả danh sách. Che SĐT, không trả tên khách. SĐT không khớp mã đơn thì từ chối |
| `check_inventory` | 0 | Hiểu tên gọi khác ("áo phông", "quần bò"), gõ không dấu, và size/màu viết lẫn trong tên ("áo thun trắng size M"). Hàng shop không bán ("áo mưa", "áo dài") thì báo không có. Hết hàng thì gợi ý biến thể còn hàng |
| `create_ticket` | 1 | Gọi lại y hệt thì trả ticket cũ, không tạo trùng. Đơn của khách khác thì từ chối (trừ `KHACH_LE`) |
| `execute_refund_or_return` | 3 | Kiểm tra lại trạng thái, hạn 7 ngày, số tiền, giao dịch trùng. Trạng thái "đã hoàn" được suy từ `refunds.json` khi tra đơn |

Ví dụ lỗi:

```json
{"ok": false,
 "error": "Giá trị không hợp lệ: order_id='1002'.",
 "hint": "Sửa rồi gọi lại. order_id: Mã đơn dạng SV + 4 chữ số, ví dụ SV1001"}
```

## 4. MCP Server (F9)

- Server chỉ expose `lookup_order` và `check_inventory`. Tool ghi ở lại trong tiến trình agent, nơi có audit log và bước duyệt.
- Client giữ một kết nối dùng lại: lần đầu khoảng 6 giây, các lần sau khoảng 0,02 giây (đo trên máy Windows của TV2). Server chết thì tự nối lại một lần; vẫn hỏng thì trả lỗi đúng dạng `ok/error/hint`.
- API key không được truyền sang tiến trình server.

## 5. Kiểm thử

```bash
python -m pytest -q                  # toàn bộ, offline
python -m pytest -q tests/test_tv2_inventory.py tests/test_tv2_contract.py   # unit test từng tool
python tests/test_tv2_tools.py       # riêng tool và dữ liệu
python tests/test_tv2_mcp.py         # riêng MCP, chạy server thật
```

Kết quả trên nhánh này: 343 test qua, phủ 98% code của TV2 (tính cả nhánh rẽ).

| File | Kiểm tra gì |
|---|---|
| `test_tv2_inventory.py` | Cách khách gọi tên hàng, hàng shop không bán, size/màu không có, và đối chiếu tồn kho, giá của cả 100 biến thể với file gốc |
| `test_tv2_contract.py` | Đối chiếu cả 22 đơn với file gốc, hạn hoàn tiền của từng đơn, giới hạn số tiền, đầu vào sai, lỗi khi ghi file |
| `test_tv2_tools.py` | Dữ liệu nhất quán với chính sách phí ship, biên 7 và 8 ngày, 8 lần duyệt đồng thời chỉ ghi một giao dịch, `run_agent` của TV1 chạy với tool thật |
| `test_tv2_mcp.py` | Kết quả qua MCP giống hệt gọi trực tiếp, tự nối lại, đọc đúng thư mục dữ liệu |

Để chắc rằng test thật sự bắt được lỗi, 27 quy tắc trong code đã được cố tình phá từng cái một (ví dụ đổi hạn 7 ngày thành 8). Lần đầu test bắt được 25; hai chỗ sót ở phần chống hoàn tiền hai lần đã có test bổ sung và đều bị bắt.

## 6. Giới hạn đã biết

- Chưa chạy với model thật Qwen-27B; `run_agent` mới được test bằng model giả theo kịch bản.
- Khách hỏi một kiểu shop không có nhưng trùng một phần tên thì tool trả mẫu gần nhất: "áo len cổ tròn" ra Áo Thun Cotton Cổ Tròn. Tên thật luôn có trong kết quả, nên prompt cần dặn model nói đúng tên đó với khách.
- `update_ticket_note` (mức 2, tuỳ chọn) chưa làm.
- Khoá ghi chỉ có tác dụng trong một tiến trình. Hai chương trình cùng ghi vào một thư mục dữ liệu có thể ghi đè nhau.
- Ai biết mã đơn đều tra được đơn đó (không kèm thông tin cá nhân). Hệ thống thật cần xác thực khách.
