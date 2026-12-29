const ARGUMENT_NAMES = {
	dmCommand: "隐藏交互式弹幕",
	followingHotTopics: "隐藏关注页热门话题",
	followingMostVisited: "隐藏关注页最常访问",
	followingMostVisitedLiveOnly: "关注页最常访问仅显示直播",
	hideCreatorCenter: "隐藏我的页创作中心",
	hideMineVip: "隐藏我的页开通会员",
	unlockPaidGarment: "解锁付费个性装扮",
	hideSearchTrending: "隐藏搜索页热搜",
	hideSearchDefaultWords: "隐藏搜索框热词",
	hideSearchDiscover: "隐藏搜索页搜索发现",
	hideSearchGamePromo: "隐藏搜索结果页游戏推广",
	hideSearchRelated: "隐藏搜索结果页相关搜索",
	hideViewEndPage: "隐藏播放结束页广告",
	feedVideoOnly: "过滤推荐页视频流",
	hideFeedVertical: "过滤推荐页竖屏视频",
	hideLiveBanner: "隐藏直播页顶部轮播图",
	liveHighestQuality: "直播强制最高画质",
	cdnOptimize: "CDN优化",
	pcdnHost: "CDN主机名",
};
function argumentValues() {
	const values = {};
	if (typeof $argument === "object" && $argument) {
		for (const key of Object.keys(ARGUMENT_NAMES)) {
			const name = ARGUMENT_NAMES[key];
			if (name in $argument) values[key] = key === "pcdnHost" && typeof $argument[name] === "string" ? parseInt($argument[name], 10) : $argument[name];
		}
	}
	return values;
}
const SETTINGS_STORAGE_KEY = "BiliBiliEx.Settings";
function loadSettings() {
	const settings = {};
	Object.assign(settings, argumentValues());
	const stored = $persistentStore.read(SETTINGS_STORAGE_KEY);
	if (stored) Object.assign(settings, JSON.parse(stored));
	return settings;
}

function enabled(settings, key) {
	return !(key in settings) || settings[key] === true || settings[key] === 1;
}

function emptyGrpc() {
	$done({
		response: {
			status: 200,
			headers: { "Content-Type": "application/grpc", "Content-Length": "5", "grpc-status": "0" },
			body: new Uint8Array(5),
		},
	});
}

function runViewEndRequest(settings) {
	if (!enabled(settings, "hideViewEndPage")) {
		$done({});
		return;
	}
	emptyGrpc();
}

function runLiveQualityRequest(settings) {
	if (!enabled(settings, "liveHighestQuality")) {
		$done({});
		return;
	}
	const raw = $request.url;
	const hashIndex = raw.indexOf("#");
	const head = hashIndex >= 0 ? raw.slice(0, hashIndex) : raw;
	const tail = hashIndex >= 0 ? raw.slice(hashIndex) : "";
	const queryIndex = head.indexOf("?");
	if (queryIndex < 0) {
		$done({});
		return;
	}
	let changed = false;
	const params = head.slice(queryIndex + 1).split("&").map(param => {
		const eq = param.indexOf("=");
		const key = eq >= 0 ? param.slice(0, eq) : param;
		if (key !== "qn") return param;
		if (eq >= 0 && param.slice(eq + 1) === "30000") return param;
		changed = true;
		return "qn=30000";
	});
	if (!changed) {
		$done({});
		return;
	}
	$done({ url: head.slice(0, queryIndex + 1) + params.join("&") + tail });
}

function runSearchWordsRequest(settings, pathname) {
	if (!enabled(settings, "hideSearchDefaultWords")) {
		$done({});
		return;
	}
	if (pathname === "/bilibili.app.interface.v1.Search/DefaultWords") {
		emptyGrpc();
	} else {
		$done({
			response: {
				status: 200,
				headers: { "Content-Type": "application/json" },
				body: "{}",
			},
		});
	}
}

(function () {
	const pathname = new URL($request.url).pathname;
	const settings = loadSettings();
	if (pathname === "/bilibili.app.viewunite.v1.View/ViewEndPage") {
		runViewEndRequest(settings);
	} else if (pathname === "/bilibili.app.interface.v1.Search/DefaultWords" || /^\/search_svr\/v\d+\/Search\/recommend_words$/.test(pathname)) {
		runSearchWordsRequest(settings, pathname);
	} else if (pathname === "/xlive/app-room/v2/index/getRoomPlayInfo") {
		runLiveQualityRequest(settings);
	} else {
		$done({});
	}
})();
