#!/bin/bash
# Lệnh tắt cho bài tập B2 (Odoo 16 CE). Dùng: ./scripts/odoo.sh <lệnh> [db]
#   init   : tạo DB mới, cài base + sale_management + sale_stock + l10n_vn, không demo      (mặc định DB train02)
#   run    : chạy server chế độ dev (localhost:8069)
#   install: cài module training_sale_return vào DB
#   update : -u training_sale_return
#   test   : chạy test của module
#   shell  : odoo-bin shell (nhớ env.cr.rollback() nếu chỉ thử)
#   newdb  : DB trắng chỉ cài training_sale_return (vd: newdb train_e1)
#   uninstall: gỡ training_sale_return khỏi DB
#   dropdb : xoá DB + filestore
# Tên DB phải bắt đầu bằng "train" (dbfilter = ^train.*$).
set -euo pipefail

ODOO_DIR="$HOME/odoo-dev/odoo16"
CONF="$(cd "$(dirname "$0")/.." && pwd)/config/odoo.conf"
PY="$HOME/miniforge3/envs/odoo16/bin/python"
MODULE="${MODULE:-training_sale_return}"
CMD="${1:-run}"
DB="${2:-train02}"

export PATH="$HOME/miniforge3/envs/odoo16/bin:$HOME/odoo-dev/tools/wkhtmltox/bin:$PATH"
ODOO=("$PY" "$ODOO_DIR/odoo-bin" -c "$CONF" -d "$DB")

case "$CMD" in
  init)    "${ODOO[@]}" -i base,sale_management,sale_stock,l10n_vn --without-demo=all --stop-after-init ;;
  run)     "${ODOO[@]}" --dev=xml,reload,qweb ;;
  install) "${ODOO[@]}" -i "$MODULE" --stop-after-init ;;
  update)  "${ODOO[@]}" -u "$MODULE" --stop-after-init ;;
  # Cổng riêng 8070: HttpCase gọi chính server test; nếu trùng cổng 8069 với server dev đang chạy
  # thì request bay sang server dev (không thấy dữ liệu chưa commit) -> test portal đỏ oan.
  test)    "${ODOO[@]}" -u "$MODULE" --test-tags "/$MODULE" --http-port=8070 --stop-after-init ;;
  shell)   "$PY" "$ODOO_DIR/odoo-bin" shell -c "$CONF" -d "$DB" ;;
  newdb)   # DB trắng: tạo DB mới, không demo, chỉ cài module của bạn (+ depends tự kéo theo)
           "${ODOO[@]}" -i "$MODULE" --without-demo=all --stop-after-init ;;
  uninstall) # Odoo 16 không có cờ CLI để gỡ module: gỡ qua shell
           echo "env['ir.module.module'].search([('name', '=', '$MODULE')]).button_immediate_uninstall(); env.cr.commit()" \
             | "$PY" "$ODOO_DIR/odoo-bin" shell -c "$CONF" -d "$DB" --no-http ;;
  dropdb)  # Xoá hẳn DB + filestore
           "$PY" "$ODOO_DIR/odoo-bin" db -c "$CONF" drop "$DB" ;;
  *) echo "Lệnh không hợp lệ: $CMD (init|run|install|update|test|shell|newdb|uninstall|dropdb)"; exit 1 ;;
esac
