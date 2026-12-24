/**
 * Expo Empodera+ — envio de emails pelo Gmail (Google Apps Script).
 *
 * A app Expo Empodera+ (no Railway) chama este script por HTTPS para enviar os códigos de confirmação
 * e de recuperação da palavra-passe. Os emails saem do Gmail de quem publicou o script,
 * com o nome «Expo Empodera+». Grátis, até cerca de 100 emails por dia.
 *
 * O segredo NÃO fica neste código: corre uma vez a função criarSegredo() (botão Executar).
 * Ela guarda um segredo novo nas Propriedades do script (EXPO_SECRET) e mostra-o no
 * Registo de execução, para o copiares para o Railway como APPS_SCRIPT_SECRET.
 */

/** Corre uma vez: cria o segredo partilhado com a app e mostra-o no Registo de execução. */
function criarSegredo() {
  var s = Utilities.getUuid().replace(/-/g, '') + Utilities.getUuid().replace(/-/g, '');
  PropertiesService.getScriptProperties().setProperty('EXPO_SECRET', s);
  Logger.log('Copia este segredo para o Railway (variável APPS_SCRIPT_SECRET): ' + s);
  Logger.log('Emails que ainda podes enviar hoje: ' + MailApp.getRemainingDailyQuota());
}

function doPost(e) {
  try {
    var secret = PropertiesService.getScriptProperties().getProperty('EXPO_SECRET');
    var d = JSON.parse(e.postData.contents);
    if (!secret || secret.length < 32 || d.secret !== secret) return answer_({ ok: false, error: 'segredo errado' });
    var to = String(d.to || '').trim();
    if (!/^[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+$/.test(to)) return answer_({ ok: false, error: 'email inválido' });
    MailApp.sendEmail({
      to: to,
      subject: String(d.subject || 'Expo Empodera+').slice(0, 200),
      body: String(d.text || '').slice(0, 20000),
      htmlBody: String(d.html || '').slice(0, 100000),
      name: 'Expo Empodera+'
    });
    return answer_({ ok: true, quota: MailApp.getRemainingDailyQuota() });
  } catch (err) {
    return answer_({ ok: false, error: String(err).slice(0, 200) });
  }
}

/** Para testar a ligação no navegador: abrir o endereço da implantação mostra «Expo Empodera+ email: pronto». */
function doGet() {
  return ContentService.createTextOutput('Expo Empodera+ email: pronto');
}

function answer_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
