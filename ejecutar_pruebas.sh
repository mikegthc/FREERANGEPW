#!/bin/bash

# --- CONFIGURACIÓN DE CREDENCIALES ---
# Al ponerlas aquí, puedes dejar tus archivos JSON vacíos por seguridad
USER="suite-admin@digital-loop.com"
PASS="Dloop.123!"

echo "-----------------------------------------------"
echo "🚀 Iniciando Ejecución de Newman: AZ Saas"
echo "-----------------------------------------------"

# Ejecución de Newman
# -e: usa tu archivo de ambiente
# --env-var: inyecta el usuario y pass "al vuelo"
# -r htmlextra: genera el reporte visual
newman run "newman/AZ Saas.postman_collection.json" \
  -e "newman/AZ Saas - Dev.postman_environment.json" \
  --env-var "username=$USER" \
  --env-var "password=$PASS" \
  -r htmlextra \
  --reporter-htmlextra-title "Reporte de Pruebas AZ Saas - $(date +'%d/%m/%Y')"

echo ""
echo "✅ Pruebas finalizadas."
echo "📂 El reporte se guardó en la carpeta 'newman'."
echo "-----------------------------------------------"

# Opcional: Descomenta la línea de abajo si quieres que el reporte se abra solo
# xdg-open newman/*.html
