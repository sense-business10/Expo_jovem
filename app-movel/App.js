import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  BackHandler,
  KeyboardAvoidingView,
  Linking,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { StatusBar } from 'expo-status-bar';
import Constants from 'expo-constants';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { WebView } from 'react-native-webview';

/*
 * Expo Empodera+ — app de desenvolvimento para o Expo Go.
 *
 * Abre o servidor Flask que corre no teu Mac. O endereço é descoberto
 * sozinho: o Expo Go já sabe o IP do Mac (é de lá que vem o código),
 * por isso basta trocar a porta para 5050.
 * Para usar outro endereço, cria um ficheiro .env com:
 *   EXPO_PUBLIC_WEB_URL=http://192.168.1.20:5050
 */
const FLASK_PORT = 5050;

function resolveWebUrl() {
  const fromEnv = process.env.EXPO_PUBLIC_WEB_URL;
  if (fromEnv) return fromEnv.replace(/\/+$/, '');
  const hostUri = Constants.expoConfig?.hostUri ?? '';
  const host = hostUri.split(':')[0];
  return host ? `http://${host}:${FLASK_PORT}` : null;
}

const NAVY = '#24121f';
const MAGENTA = '#a8427b';

// Diz à app se a página atual tem o topo escuro (a foto do login) ou não.
const REPORT_PAGE = `
  (function () {
    // cor real de uma zona da página (o tema escuro muda-a)
    function bg(el) {
      while (el) {
        var c = getComputedStyle(el).backgroundColor;
        if (c && c !== 'transparent' && !/rgba\(.*,\s*0\)$/.test(c)) return c;
        el = el.parentElement;
      }
      return '#ffffff';
    }
    function report() {
      var b = document.body;
      if (!b || !window.ReactNativeWebView) return;
      var top = (document.getElementById('splash') && document.documentElement.classList.contains('splash-on')) ? '#8a3467'
        : document.querySelector('.auth-photo') ? '#24121f'
        : document.querySelector('.pf-band') ? '#a8427b'
        : bg(document.querySelector('.appbar') || b);
      window.ReactNativeWebView.postMessage(JSON.stringify({ type: 'page', top: top, bottom: bg(b) }));
    }
    new MutationObserver(report).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class'] });
    report();
    document.addEventListener('DOMContentLoaded', report);
    setTimeout(report, 3000);
  })();
  true;
`;

function AppShell() {
  const webUrl = useMemo(resolveWebUrl, []);
  const webRef = useRef(null);
  const [canGoBack, setCanGoBack] = useState(false);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(null);
  const [topColor, setTopColor] = useState('#24121f');
  const [bottomColor, setBottomColor] = useState('#ffffff');
  // topo escuro -> ícones da barra de estado em branco
  const darkTop = (() => {
    const m = topColor.match(/\d+(\.\d+)?/g);
    if (topColor.startsWith('#')) {
      const h = topColor.slice(1); const n = parseInt(h.length === 3 ? h.split('').map((c) => c + c).join('') : h, 16);
      return (((n >> 16) & 255) * 299 + ((n >> 8) & 255) * 587 + (n & 255) * 114) / 1000 < 150;
    }
    return m ? (+m[0] * 299 + +m[1] * 587 + +m[2] * 114) / 1000 < 150 : true;
  })();
  const [attempt, setAttempt] = useState(0);

  // Botão "voltar" do Android: recua no histórico da página antes de sair.
  useEffect(() => {
    if (Platform.OS !== 'android') return undefined;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (canGoBack && webRef.current) {
        webRef.current.goBack();
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [canGoBack]);

  const retry = useCallback(() => {
    setFailed(null);
    setLoading(true);
    setAttempt((n) => n + 1);
  }, []);

  // Links para outros sites (Google, formulários externos) abrem no navegador.
  const onShouldStart = useCallback(
    (req) => {
      if (!webUrl || req.url.startsWith(webUrl) || req.url.startsWith('about:')) return true;
      if (/^(https?|mailto|tel):/i.test(req.url)) {
        Linking.openURL(req.url).catch(() => {});
        return false;
      }
      return false;
    },
    [webUrl]
  );

  const onMessage = useCallback((event) => {
    try {
      const data = JSON.parse(event.nativeEvent.data);
      if (data.type === 'page' && typeof data.top === 'string') { setTopColor(data.top); if (typeof data.bottom === 'string') setBottomColor(data.bottom); }
    } catch {
      // mensagem que não é nossa: ignorar
    }
  }, []);

  if (!webUrl || failed) {
    return (
      <SafeAreaView style={[styles.fill, styles.dark]} edges={['top', 'bottom']}>
        <StatusBar style="light" />
        <View style={styles.errorBox}>
          <Text style={styles.brand}>Expo Empodera+</Text>
          <Text style={styles.errorTitle}>Não consegui ligar ao servidor</Text>
          <Text style={styles.errorText}>
            {webUrl ? `Tentei abrir ${webUrl}.` : 'Não encontrei o endereço do teu computador.'}
          </Text>
          <View style={styles.checklist}>
            <Text style={styles.checkItem}>1. No Mac, corre ./run.sh rede na pasta EXPO_JOVEM.</Text>
            <Text style={styles.checkItem}>2. O telemóvel e o Mac têm de estar na mesma rede Wi-Fi.</Text>
            <Text style={styles.checkItem}>3. Se o Mac pedir, permite ligações de entrada para o Python.</Text>
          </View>
          <Pressable
            onPress={retry}
            style={({ pressed }) => [styles.button, pressed && styles.buttonPressed]}
            accessibilityRole="button"
          >
            <Text style={styles.buttonText}>Tentar outra vez</Text>
          </Pressable>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={[styles.fill, { backgroundColor: topColor }]} edges={['top']}>
      <StatusBar style={darkTop ? 'light' : 'dark'} />
      <SafeAreaView style={[styles.fill, { backgroundColor: bottomColor }]} edges={['bottom']}>
        {/* O teclado encolhe a página em vez de a empurrar: o cabeçalho das conversas fica quieto, como no WhatsApp */}
        <KeyboardAvoidingView style={styles.fill} behavior="padding" enabled>
        <WebView
          key={attempt}
          ref={webRef}
          source={{ uri: webUrl }}
          style={styles.fill}
          originWhitelist={['http://*', 'https://*', 'about:*']}
          onShouldStartLoadWithRequest={onShouldStart}
          onNavigationStateChange={(nav) => setCanGoBack(nav.canGoBack)}
          onLoadEnd={() => setLoading(false)}
          onError={(e) => setFailed(e.nativeEvent.description || 'erro')}
          onHttpError={(e) => {
            if (e.nativeEvent.statusCode >= 500) setFailed(`HTTP ${e.nativeEvent.statusCode}`);
          }}
          onContentProcessDidTerminate={() => webRef.current?.reload()}
          onRenderProcessGone={() => webRef.current?.reload()}
          injectedJavaScript={REPORT_PAGE}
          onMessage={onMessage}
          applicationNameForUserAgent="ExpoJovemApp/1.0"
          sharedCookiesEnabled
          domStorageEnabled
          javaScriptEnabled
          allowsBackForwardNavigationGestures
          pullToRefreshEnabled
          setSupportMultipleWindows={false}
          allowsInlineMediaPlayback
          mediaCapturePermissionGrantType="grant"
          hideKeyboardAccessoryView
          automaticallyAdjustContentInsets={false}
          contentInsetAdjustmentBehavior="never"
          mediaPlaybackRequiresUserAction={false}
          allowsFullscreenVideo
          bounces={false}
          keyboardDisplayRequiresUserAction={false}
          overScrollMode="never"
          decelerationRate="normal"
          textZoom={100}
        />
        {loading && (
          <View style={[StyleSheet.absoluteFill, styles.dark, styles.center]} pointerEvents="none">
            <Text style={styles.brand}>Expo Empodera+</Text>
            <ActivityIndicator color="#ffffff" style={styles.spinner} />
          </View>
        )}
        </KeyboardAvoidingView>
      </SafeAreaView>
    </SafeAreaView>
  );
}

export default function App() {
  return (
    <SafeAreaProvider>
      <AppShell />
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  dark: { backgroundColor: NAVY },
  light: { backgroundColor: '#ffffff' },
  center: { alignItems: 'center', justifyContent: 'center' },
  brand: { color: '#ffffff', fontSize: 26, fontWeight: '800', letterSpacing: -0.5 },
  spinner: { marginTop: 18 },
  errorBox: { flex: 1, justifyContent: 'center', paddingHorizontal: 28 },
  errorTitle: { color: '#ffffff', fontSize: 22, fontWeight: '700', marginTop: 28 },
  errorText: { color: 'rgba(255,255,255,0.72)', fontSize: 15, lineHeight: 22, marginTop: 8 },
  checklist: {
    marginTop: 22,
    padding: 16,
    borderRadius: 16,
    backgroundColor: 'rgba(255,255,255,0.07)',
    gap: 10,
  },
  checkItem: { color: 'rgba(255,255,255,0.88)', fontSize: 14, lineHeight: 20 },
  button: {
    marginTop: 26,
    height: 54,
    borderRadius: 16,
    backgroundColor: MAGENTA,
    alignItems: 'center',
    justifyContent: 'center',
  },
  buttonPressed: { opacity: 0.85 },
  buttonText: { color: '#ffffff', fontSize: 16, fontWeight: '700' },
});

