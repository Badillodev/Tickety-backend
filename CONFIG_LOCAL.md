# Configuración local

Para mostrar Stripe Payment Element, configura ambas claves del mismo modo:

```json
{
  "STRIPE_SECRET_KEY": "sk_test_...",
  "STRIPE_PUBLISHABLE_KEY": "pk_test_...",
  "STRIPE_PLATFORM_FEE_PERCENT": 5
}
```

En producción utiliza las equivalentes `sk_live_...` y `pk_live_...`. La clave pública se entrega al navegador; la clave secreta debe permanecer solo en la configuración del backend.

`STRIPE_PLATFORM_FEE_PERCENT` es el porcentaje de cada venta que retiene Tickety como comisión de plataforma. Su valor predeterminado es `5`, admite valores entre `0` y `100`, y se aplica en céntimos para evitar errores de redondeo.

## Imágenes de eventos

Las imágenes JPG, PNG y GIF de hasta 5 MB se suben mediante la API al bucket definido por `EVENT_IMAGES_BUCKET` (por defecto, `tickety-images`). La aplicación utiliza Application Default Credentials; la cuenta de servicio necesita permiso para crear objetos en ese bucket. Para que las URL se vean sin iniciar sesión, configura la lectura pública del bucket; esto hará públicos sus objetos. Las imágenes sustituidas o de formularios cancelados no se eliminan automáticamente, ya que pueden estar compartidas por varios eventos.