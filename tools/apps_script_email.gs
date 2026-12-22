/**
 * Expo Jovem — envio de emails pelo Gmail (Google Apps Script).
 *
 * A app Expo Jovem (no Railway) chama este script por HTTPS para enviar os códigos de confirmação
 * e de recuperação da palavra-passe. Os emails saem do Gmail de quem publicou o script,
 * com o nome «Expo Jovem». Grátis, até cerca de 100 emails por dia.
 *
 * O segredo NÃO fica neste código: vai em Definições do projeto › Propriedades do script,
 * com o nome EXPO_SECRET, e o mesmo valor vai para o Railway como APPS_SCRIPT_SECRET.
 */
function doPost(e) {
  try {
    var secret = PropertiesService.getScriptProperties().getProperty('EXPO_SECRET');
    var d = JSON.parse(e.postData.contents);
    if (!secret || secret.length < 32 || d.secret !== secret) return answer_({ ok: false, error: 'segredo errado' });
    var to = String(d.to || '').trim();
    if (!/^[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+$/.test(to)) return answer_({ ok: false, error: 'email inválido' });
    MailApp.sendEmail({
      to: to,
      subject: String(d.subject || 'Expo Jovem').slice(0, 200),
      body: String(d.text || '').slice(0, 20000),
      htmlBody: String(d.html || '').slice(0, 100000),
      name: 'Expo Jovem'
    });
    return answer_({ ok: true, quota: MailApp.getRemainingDailyQuota() });
  } catch (err) {
    return answer_({ ok: false, error: String(err).slice(0, 200) });
  }
}

/** Para testar a ligação no navegador: abrir o endereço da implantação mostra «Expo Jovem email: pronto». */
function doGet() {
  return ContentService.createTextOutput('Expo Jovem email: pronto');
}

function answer_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
