import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';

import 'api.dart';

class ForsatCallScreen extends StatefulWidget {
  const ForsatCallScreen({
    super.key,
    required this.api,
    required this.callId,
    required this.isCaller,
  });

  final ForsatApi api;
  final String callId;
  final bool isCaller;

  @override
  State<ForsatCallScreen> createState() => _ForsatCallScreenState();
}

class _ForsatCallScreenState extends State<ForsatCallScreen> {
  RTCPeerConnection? _peer;
  MediaStream? _localStream;
  Timer? _pollTimer;
  Timer? _durationTimer;
  final Set<String> _receivedCandidates = {};
  final List<RTCIceCandidate> _pendingCandidates = [];
  bool _polling = false;
  bool _remoteDescriptionSet = false;
  bool _offerSent = false;
  bool _answerSent = false;
  bool _muted = false;
  bool _connected = false;
  bool _closing = false;
  int _seconds = 0;
  String _status = 'در حال آماده‌سازی تماس امن...';
  String? _error;

  static const _turnUrl = String.fromEnvironment('TURN_SERVER_URL');
  static const _turnUser = String.fromEnvironment('TURN_SERVER_USERNAME');
  static const _turnCredential = String.fromEnvironment('TURN_SERVER_CREDENTIAL');

  @override
  void initState() {
    super.initState();
    _initialize();
  }

  Future<void> _initialize() async {
    try {
      final iceServers = <Map<String, dynamic>>[
        {'urls': 'stun:stun.l.google.com:19302'},
        if (_turnUrl.isNotEmpty)
          {'urls': _turnUrl, 'username': _turnUser, 'credential': _turnCredential},
      ];
      _peer = await createPeerConnection({
        'iceServers': iceServers,
        'sdpSemantics': 'unified-plan',
      });
      _localStream = await navigator.mediaDevices.getUserMedia({
        'audio': true,
        'video': false,
      });
      for (final track in _localStream!.getAudioTracks()) {
        await _peer!.addTrack(track, _localStream!);
      }
      _peer!.onIceCandidate = (candidate) async {
        if (candidate.candidate == null || _closing) return;
        try {
          await widget.api.sendCallSignal(widget.callId, kind: 'ice', payload: candidate.toMap());
        } catch (_) {
          // The polling loop retries state synchronization; a later candidate may succeed.
        }
      };
      _peer!.onConnectionState = (state) {
        if (!mounted) return;
        final connected = state == RTCPeerConnectionState.RTCPeerConnectionStateConnected;
        setState(() {
          _connected = connected;
          if (connected) _status = 'تماس صوتی برقرار است';
          if (state == RTCPeerConnectionState.RTCPeerConnectionStateFailed) {
            _error = 'اتصال صوتی برقرار نشد؛ اتصال شبکه یا تنظیمات TURN را بررسی کنید.';
          }
        });
      };
      if (mounted) setState(() => _status = 'در انتظار پاسخ طرف مقابل...');
      _pollTimer = Timer.periodic(const Duration(milliseconds: 900), (_) => _synchronize());
      _durationTimer = Timer.periodic(const Duration(seconds: 1), (_) {
        if (mounted && _connected) setState(() => _seconds++);
      });
      await _synchronize();
    } catch (e) {
      if (mounted) setState(() {
        _error = 'راه‌اندازی تماس ممکن نشد. مجوز میکروفون و اتصال شبکه را بررسی کنید.';
        _status = e.toString();
      });
    }
  }

  Future<void> _synchronize() async {
    if (_polling || _closing || _peer == null) return;
    _polling = true;
    try {
      final call = await widget.api.getCall(widget.callId);
      final status = call['status']?.toString();
      if (status == 'rejected' || status == 'ended' || status == 'missed' || status == 'cancelled') {
        if (mounted) setState(() => _status = 'تماس پایان یافت');
        await _finish(notifyServer: false);
        return;
      }
      if (status != 'accepted') {
        if (mounted) setState(() => _status = 'در حال زنگ خوردن برای طرف مقابل...');
        return;
      }

      if (widget.isCaller && !_offerSent) {
        final offer = await _peer!.createOffer();
        await _peer!.setLocalDescription(offer);
        await widget.api.sendCallSignal(widget.callId, kind: 'offer', payload: {'sdp': offer.sdp ?? ''});
        _offerSent = true;
        if (mounted) setState(() => _status = 'در حال برقراری تماس صوتی...');
      }

      if (!widget.isCaller && !_remoteDescriptionSet && call['offer_sdp'] is String) {
        await _peer!.setRemoteDescription(RTCSessionDescription(call['offer_sdp'] as String, 'offer'));
        _remoteDescriptionSet = true;
        await _flushCandidates();
        final answer = await _peer!.createAnswer();
        await _peer!.setLocalDescription(answer);
        await widget.api.sendCallSignal(widget.callId, kind: 'answer', payload: {'sdp': answer.sdp ?? ''});
        _answerSent = true;
        if (mounted) setState(() => _status = 'در حال برقراری تماس صوتی...');
      }

      if (widget.isCaller && _offerSent && !_remoteDescriptionSet && call['answer_sdp'] is String) {
        await _peer!.setRemoteDescription(RTCSessionDescription(call['answer_sdp'] as String, 'answer'));
        _remoteDescriptionSet = true;
        await _flushCandidates();
      }

      final candidates = call['ice_candidates'] as List? ?? const [];
      final remoteId = widget.isCaller ? call['callee_user_id']?.toString() : call['caller_user_id']?.toString();
      for (final raw in candidates) {
        if (raw is! Map || raw['user_id']?.toString() != remoteId || raw['candidate'] is! Map) continue;
        final payload = Map<String, dynamic>.from(raw['candidate'] as Map);
        final fingerprint = jsonEncode(payload);
        if (!_receivedCandidates.add(fingerprint)) continue;
        final candidate = RTCIceCandidate(
          payload['candidate']?.toString(),
          payload['sdpMid']?.toString(),
          (payload['sdpMLineIndex'] as num?)?.toInt(),
        );
        if (_remoteDescriptionSet) {
          await _peer!.addCandidate(candidate);
        } else {
          _pendingCandidates.add(candidate);
        }
      }
    } catch (e) {
      if (mounted && !_closing) setState(() => _error = 'خطا در برقراری تماس: $e');
    } finally {
      _polling = false;
    }
  }

  Future<void> _flushCandidates() async {
    for (final candidate in _pendingCandidates) {
      await _peer!.addCandidate(candidate);
    }
    _pendingCandidates.clear();
  }

  Future<void> _toggleMute() async {
    _muted = !_muted;
    for (final track in _localStream?.getAudioTracks() ?? <MediaStreamTrack>[]) {
      track.enabled = !_muted;
    }
    if (mounted) setState(() {});
  }

  Future<void> _finish({bool notifyServer = true}) async {
    if (_closing) return;
    _closing = true;
    _pollTimer?.cancel();
    _durationTimer?.cancel();
    if (notifyServer) {
      try { await widget.api.endCall(widget.callId); } catch (_) {}
    }
    try { await _peer?.close(); } catch (_) {}
    try { await _localStream?.dispose(); } catch (_) {}
    if (mounted && Navigator.canPop(context)) Navigator.pop(context);
  }

  String get _duration {
    final minutes = (_seconds ~/ 60).toString().padLeft(2, '0');
    final seconds = (_seconds % 60).toString().padLeft(2, '0');
    return '$minutes:$seconds';
  }

  @override
  void dispose() {
    _closing = true;
    _pollTimer?.cancel();
    _durationTimer?.cancel();
    unawaited(_peer?.close() ?? Future<void>.value());
    unawaited(_localStream?.dispose() ?? Future<void>.value());
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFF103C36),
    appBar: AppBar(
      backgroundColor: const Color(0xFF103C36),
      foregroundColor: Colors.white,
      title: const Text('تماس امن فرصت'),
      leading: IconButton(onPressed: () => _finish(), icon: const Icon(Icons.keyboard_arrow_down)),
    ),
    body: SafeArea(child: Center(child: Padding(
      padding: const EdgeInsets.all(28),
      child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
        Container(
          width: 116, height: 116,
          decoration: BoxDecoration(color: Colors.white.withValues(alpha: .12), shape: BoxShape.circle),
          child: const Icon(Icons.call, size: 54, color: Colors.white),
        ),
        const SizedBox(height: 28),
        const Text('فرصت', style: TextStyle(color: Colors.white, fontSize: 28, fontWeight: FontWeight.w900)),
        const SizedBox(height: 10),
        Text(_connected ? _duration : _status, textAlign: TextAlign.center,
          style: const TextStyle(color: Colors.white70, fontSize: 16)),
        if (_error != null) Padding(padding: const EdgeInsets.only(top: 18),
          child: Text(_error!, textAlign: TextAlign.center, style: const TextStyle(color: Colors.orangeAccent))),
        const SizedBox(height: 60),
        Row(mainAxisAlignment: MainAxisAlignment.center, children: [
          _CallAction(icon: _muted ? Icons.mic_off : Icons.mic, label: _muted ? 'فعال‌کردن میکروفون' : 'قطع میکروفون', onTap: _toggleMute),
          const SizedBox(width: 28),
          _CallAction(icon: Icons.call_end, label: 'پایان تماس', color: Colors.red, onTap: _finish),
        ]),
      ]),
    ))),
  );
}

class _CallAction extends StatelessWidget {
  const _CallAction({required this.icon, required this.label, required this.onTap, this.color});
  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final Color? color;

  @override
  Widget build(BuildContext context) => Column(children: [
    IconButton.filled(
      onPressed: onTap,
      icon: Icon(icon),
      iconSize: 30,
      style: IconButton.styleFrom(backgroundColor: color ?? Colors.white24, foregroundColor: Colors.white, padding: const EdgeInsets.all(18)),
    ),
    const SizedBox(height: 8),
    Text(label, style: const TextStyle(color: Colors.white70, fontSize: 12)),
  ]);
}
