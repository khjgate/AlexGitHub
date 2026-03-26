// 로더 초기화 전에도 콘솔에서 바로 호출 가능하도록 전역 진단 함수를 먼저 선언한다.
var checkNaverMapServiceCall = function checkNaverMapServiceCall() {
  // 로더가 아직 실행되기 전이면 기본 안내를 반환한다.
  if (!window.__naverMapDiag) {
    var fallback = {
      sdkRequested: false,
      sdkLoaded: false,
      mapsNamespaceReady: false,
      error: "naver-map-loader.js가 아직 초기화되지 않았습니다.",
      currentUri: (window.location.origin + window.location.pathname),
    };
    console.log("[네이버지도][진단]", fallback);
    return fallback;
  }

  console.log("[네이버지도][진단]", window.__naverMapDiag);
  return window.__naverMapDiag;
};

window.checkNaverMapServiceCall = checkNaverMapServiceCall;
// 함수명을 헷갈려도 동작하도록 별칭을 제공한다.
window.checkNaverMapService = checkNaverMapServiceCall;

// 네이버 지도 SDK 동적 로더 + 호출 진단 로직
(function loadNaverMapSdk() {
  var EXPECTED_LOCAL_URIS = [
    "http://localhost:5100/",
    "http://127.0.0.1:5100/",
  ];

  function maskKey(key) {
    if (!key) return "";
    return key.substring(0, 4) + "***";
  }

  function getUriWithTrailingSlash(uri) {
    return uri.endsWith("/") ? uri : uri + "/";
  }

  function isNaverMapNamespaceReady() {
    return !!(window.naver && window.naver.maps);
  }

  function printDiagnostic() {
    // 콘솔에서 언제든 호출해 현재 상태를 확인할 수 있다.
    return checkNaverMapServiceCall();
  }

  var key = (window.NAVER_MAP_CLIENT_ID || "").trim();
  var currentUri = getUriWithTrailingSlash(window.location.origin + window.location.pathname);
  var sdkUrls = [
    "https://oapi.map.naver.com/openapi/v3/maps.js?ncpKeyId=" + encodeURIComponent(key),
    "https://openapi.map.naver.com/openapi/v3/maps.js?ncpClientId=" + encodeURIComponent(key),
  ];

  window.__naverMapSdkStatus = "loading";
  window.__naverMapDiag = {
    requestedAt: new Date().toISOString(),
    clientIdMasked: maskKey(key),
    currentUri: currentUri,
    sdkUrl: sdkUrls[0],
    sdkUrlCandidates: sdkUrls,
    sdkAttempt: 0,
    sdkRequested: false,
    sdkLoaded: false,
    mapsNamespaceReady: false,
    error: null,
    warning: null,
  };
  window.checkNaverMapServiceCall = printDiagnostic;
  window.checkNaverMapService = printDiagnostic;

  console.log("[네이버지도] SDK 로딩 시작...");
  console.log("[네이버지도] Client ID:", maskKey(key));
  console.log("[네이버지도] URI:", currentUri);

  if (!key || key === "YOUR_NAVER_MAP_CLIENT_ID") {
    window.__naverMapSdkStatus = "disabled";
    window.__naverMapDiag.error = "NAVER_MAP_CLIENT_ID가 비어 있습니다.";
    console.error("[네이버지도] 설정 오류: NAVER_MAP_CLIENT_ID가 설정되지 않았습니다.");
    return;
  }

  if (EXPECTED_LOCAL_URIS.indexOf(currentUri) === -1) {
    window.__naverMapDiag.warning = "현재 URI가 로컬 권장 허용 URL 목록에 없습니다.";
    console.warn("[네이버지도] URI 점검 필요:", {
      currentUri: currentUri,
      expectedExamples: EXPECTED_LOCAL_URIS,
    });
  }

  function verifyNamespace(onReady, onFail) {
    // SDK onload 이후 네임스페이스가 실제 준비되었는지 짧게 재확인한다.
    var retry = 0;
    var maxRetry = 10;
    var timer = setInterval(function () {
      retry += 1;
      if (isNaverMapNamespaceReady()) {
        clearInterval(timer);
        onReady();
        return;
      }

      if (retry >= maxRetry) {
        clearInterval(timer);
        onFail();
      }
    }, 200);
  }

  function tryLoad(urlIndex) {
    if (urlIndex >= sdkUrls.length) {
      window.__naverMapSdkStatus = "error";
      window.__naverMapDiag.error = "모든 SDK URL 시도 후 인증 실패";
      console.error("[네이버지도] 모든 동적 로딩 시도 실패", {
        clientId: window.__naverMapDiag.clientIdMasked,
        uri: window.__naverMapDiag.currentUri,
        tried: window.__naverMapDiag.sdkUrlCandidates,
      });
      return;
    }

    var sdkUrl = sdkUrls[urlIndex];
    window.__naverMapDiag.sdkAttempt = urlIndex + 1;
    window.__naverMapDiag.sdkUrl = sdkUrl;
    window.__naverMapDiag.sdkRequested = true;

    var script = document.createElement("script");
    script.src = sdkUrl;
    script.async = false;

    var timeoutId = setTimeout(function () {
      if (window.__naverMapDiag.sdkLoaded) return;
      console.error("[네이버지도] SDK 로딩 타임아웃, 다음 URL로 재시도합니다.", { sdkUrl: sdkUrl });
      tryLoad(urlIndex + 1);
    }, 10000);

    script.onload = function () {
      clearTimeout(timeoutId);

      verifyNamespace(
        function onReady() {
          window.__naverMapDiag.sdkLoaded = true;
          window.__naverMapDiag.mapsNamespaceReady = true;
          window.__naverMapSdkStatus = "ready";
          console.log("[네이버지도] SDK 로드 완료 및 maps 네임스페이스 확인 완료", { sdkUrl: sdkUrl });
        },
        function onFail() {
          console.warn("[네이버지도] SDK onload 이후 maps 객체 미준비, 다음 URL로 재시도합니다.", { sdkUrl: sdkUrl });
          tryLoad(urlIndex + 1);
        }
      );
    };

    script.onerror = function () {
      clearTimeout(timeoutId);
      console.warn("[네이버지도] SDK 스크립트 로딩 실패, 다음 URL로 재시도합니다.", { sdkUrl: sdkUrl });
      tryLoad(urlIndex + 1);
    };

    document.head.appendChild(script);
    console.log("[네이버지도] script 태그 삽입 완료:", sdkUrl);
  }

  tryLoad(0);
})();
