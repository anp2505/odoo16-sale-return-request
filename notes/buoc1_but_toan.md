# Sổ bút toán – bước 3 (kho nhận), 4 (hoá đơn giảm), 5a/5b (hoàn tiền / cấn trừ)

Ví dụ: quán A mua 5 hộp trà, giá 100.000, thuế 10%, giá vốn 60.000. Đã giao, đã xuất hoá đơn 550.000. Quán trả lại 2 hộp.

**Nguồn:** thao tác tay trên giao diện Odoo 16 CE, DB `train03` (chart `l10n_vn`), rồi đọc Journal Items trong DB. Số dưới đây là bút toán Odoo ghi thật. Hai kịch bản chạy trên hai đơn riêng: S00001 (5a) và S00002 (5b).

## Cấu hình tài khoản kho

Danh mục *All / Saleable*: Inventory Valuation = Automated, Costing = Average. **Anglo-Saxon bật** (không có ô tick trên giao diện CE, bật bằng shell: `env.company.anglo_saxon_accounting = True`).

| Ô cấu hình | Tài khoản | Ghi chú |
|---|---|---|
| Stock Valuation | 1561 Hàng hoá | Tồn kho |
| Stock Input | 15691 Stock Interim (Received) | Tài khoản trung gian phía mua, tạo mới |
| Stock Output | 15692 Stock Interim (Delivered) | Tài khoản trung gian phía bán, tạo mới |
| Income | 5111 Doanh thu | |
| Expense | 632 Giá vốn | Không để 1561, vì đây là tài khoản giá vốn trên hoá đơn |

Hai tài khoản 15691 và 15692 là loại Current Assets, bật Allow Reconciliation. Chúng là **giả định, chờ kế toán xác nhận** (câu 9).

**Vì sao Output không dùng 632:** bật Anglo-Saxon thì hoá đơn bán ghi Nợ 632, Có Stock Output. Nếu Stock Output cũng là 632 thì cặp này tự triệt tiêu và giá vốn mất. Còn nếu tắt Anglo-Saxon, Odoo ghi giá vốn thẳng vào tài khoản Stock Output lúc giao hàng, nên giá vốn nằm ở 15692 và không bao giờ sang 632. Vì vậy bộ 15691/15692 chỉ đúng khi Anglo-Saxon **bật** (đây là chế độ duy nhất trong tài liệu này).

Tài khoản hay gặp: 131 phải thu khách, 1561 hàng hoá, 632 giá vốn, 5111 doanh thu, 33311 thuế GTGT đầu ra, 1125 tiền thu chờ đối chiếu, 1126 tiền chi chờ đối chiếu.

---

## Trước đó

**Nhập tồn 10 hộp** (10 × 60.000, bút toán khởi tạo khi áp dụng tồn kho)

| TK | Tên | Nợ | Có |
|---|---|---:|---:|
| 1561 | Hàng hoá | 600.000 | |
| 15691 | Stock Interim (Received) | | 600.000 |
| | **Cộng** | **600.000** | **600.000** |

**Giao 5 hộp** (phiếu xuất, 5 × 60.000)

| TK | Tên | Nợ | Có |
|---|---|---:|---:|
| 15692 | Stock Interim (Delivered) | 300.000 | |
| 1561 | Hàng hoá | | 300.000 |
| | **Cộng** | **300.000** | **300.000** |

**Hoá đơn bán 550.000**

| TK | Tên | Nợ | Có |
|---|---|---:|---:|
| 131 | Phải thu khách | 550.000 | |
| 632 | Giá vốn | 300.000 | |
| 5111 | Doanh thu | | 500.000 |
| 33311 | Thuế GTGT đầu ra | | 50.000 |
| 15692 | Stock Interim (Delivered) | | 300.000 |
| | **Cộng** | **850.000** | **850.000** |

Hoá đơn bán đưa giá vốn 300.000 vào 632 cùng kỳ với doanh thu và đóng lại số 15692 vừa ghi lúc giao hàng.

---

## Bước 3 – Kho nhận 2 hộp (phiếu nhập trả, Validate)

Giá trị: 2 × 60.000 = 120.000.

| TK | Tên | Nợ | Có |
|---|---|---:|---:|
| 1561 | Hàng hoá | 120.000 | |
| 15692 | Stock Interim (Delivered) | | 120.000 |
| | **Cộng** | **120.000** | **120.000** |

- Hàng về lại kho nên 1561 tăng 120.000.
- Chỉ đảo tài khoản trung gian. 632 chưa đổi vì giá vốn chỉ đảo khi lập hoá đơn giảm (bước 4).
- Odoo lấy **Stock Output** cho hàng khách trả, không phải Stock Input (Stock Input là phía mua hàng).
- `qty_delivered` từ 5 còn 3, `qty_to_invoice` = -2. Tiền và công nợ chưa đổi, quán vẫn nợ 550.000.

---

## Bước 4 – Kế toán lập hoá đơn giảm 220.000

Tạo từ đơn bán (Create Invoice sau khi đã nhập trả), không dùng nút Credit Note trên hoá đơn.

| TK | Tên | Nợ | Có |
|---|---|---:|---:|
| 5111 | Doanh thu | 200.000 | |
| 33311 | Thuế GTGT đầu ra | 20.000 | |
| 15692 | Stock Interim (Delivered) | 120.000 | |
| 131 | Phải thu khách | | 220.000 |
| 632 | Giá vốn | | 120.000 |
| | **Cộng** | **340.000** | **340.000** |

- Doanh thu giảm 200.000, thuế phải nộp giảm 20.000, quán nợ ít đi 220.000.
- Cặp Nợ 15692, Có 632 (120.000) đảo giá vốn cùng kỳ với doanh thu. Giá vốn ròng của đơn là 300.000 - 120.000 = 180.000, đúng 3 hộp còn bán.
- Dòng giá vốn chỉ xuất hiện khi bấm **Confirm**. Ở trạng thái Draft hoá đơn giảm mới có 3 dòng (5111, 33311, 131).

---

## Bước 5a – Quán đã trả tiền: hoàn tiền (đơn S00001)

Điều kiện: hoá đơn bán đã thu đủ 550.000 trước, rồi mới hoàn.

**Thu tiền hoá đơn bán (trước đó)**

| TK | Tên | Nợ | Có |
|---|---|---:|---:|
| 1125 | Outstanding Receipts | 550.000 | |
| 131 | Phải thu khách | | 550.000 |
| | **Cộng** | **550.000** | **550.000** |

**Hoàn tiền (Register Payment trên hoá đơn giảm)**

| TK | Tên | Nợ | Có |
|---|---|---:|---:|
| 131 | Phải thu khách | 220.000 | |
| 1126 | Outstanding Payments | | 220.000 |
| | **Cộng** | **220.000** | **220.000** |

Công nợ 131 của quán A:

| Sự kiện | Nợ | Có | Số dư 131 |
|---|---:|---:|---:|
| Hoá đơn bán | 550.000 | | Nợ 550.000 |
| Quán thanh toán hoá đơn bán | | 550.000 | 0 |
| Hoá đơn giảm (bước 4) | | 220.000 | Có 220.000 (công ty nợ quán) |
| Hoàn tiền (bước 5a) | 220.000 | | 0 |

- Cả hai hoá đơn sang `paid`, 131 về 0.
- 1125 và 1126 là khoản chờ, chuyển sang 112 khi đối chiếu sao kê ngân hàng. Vì vậy `payment_state` có thể là `in_payment` (xem câu 5).

---

## Bước 5b – Quán chưa trả: cấn trừ (đơn S00002)

Bước 1 đến 4 giống hệt 5a. Hoá đơn bán chưa thu tiền. Sau khi Confirm hoá đơn giảm, mở **hoá đơn gốc** và bấm *Add* ở Outstanding credits.

**Không có bút toán mới.** Odoo chỉ ghép (reconcile) dòng 131 của hoá đơn giảm với dòng 131 của hoá đơn gốc:

| Phải thu 131 của quán A | Nợ | Có |
|---|---:|---:|
| Hoá đơn bán | 550.000 | |
| Hoá đơn giảm | | 220.000 |
| **Còn nợ** | **330.000** | |

Trạng thái đã quan sát:
- Hoá đơn giảm: `paid`, còn nợ 0, dù không có tiền ra.
- Hoá đơn gốc: **`partial`**, còn nợ 330.000, `not_paid` chỉ đúng trước khi cấn trừ.
- Không có dòng 1125 hay 1126 nào cho đơn này.

Lưu ý cho câu 5 và 6: điều kiện Hoàn tất của yêu cầu chỉ nên kiểm hoá đơn **giảm** (`paid` hoặc `in_payment`), không kiểm hoá đơn gốc. Hoá đơn gốc ở 5b là `partial` và vẫn hợp lệ.

---

## Số dư sau cả hai đơn (S00001 + S00002)

| TK | Tên | Số dư | Ý nghĩa |
|---|---|---:|---|
| 15691 | Stock Interim (Received) | Có 600.000 | Bút toán khởi tạo tồn, chưa đối ứng |
| 15692 | Stock Interim (Delivered) | **0** | Giao, hoá đơn và nhập trả đóng hết |
| 1561 | Hàng hoá | Nợ 240.000 | 4 hộp × 60.000, khớp tồn kho |
| 632 | Giá vốn | Nợ 360.000 | 6 hộp bán ròng × 60.000 |
| 5111 | Doanh thu | Có 600.000 | 6 hộp × 100.000 |
| 33311 | Thuế GTGT đầu ra | Có 60.000 | |
| 131 | Phải thu | Nợ 330.000 | Còn lại của S00002 |
| 1125 | Outstanding Receipts | Nợ 550.000 | Thu của S00001 |
| 1126 | Outstanding Payments | Có 220.000 | Hoàn tiền S00001 |

15692 về 0 là dấu hiệu bút toán kho và hoá đơn khớp nhau. Tồn kho còn 4 hộp, khớp `qty_delivered` (3 + 3 hộp bán ròng, từ 10 nhập).

## Kiểm tra chéo với đề bài

Khớp bảng ví dụ trong đề: trị giá nhập trả 120.000, hoá đơn giảm 220.000 (200.000 + 20.000), quán còn nợ 330.000 khi cấn trừ.
