import 'package:flutter/widgets.dart';

/// Plays a short fade-and-slide when [animate] is true at mount time.
///
/// Used for cards that arrive while the panel is open; cards already there
/// when it opens show up without motion.
class Appear extends StatefulWidget {
  /// Creates the entrance animation around [child].
  const Appear({required this.animate, required this.child, super.key});

  /// Whether to play the entrance; read once, at mount.
  final bool animate;

  /// The animated content.
  final Widget child;

  /// Length of the entrance.
  static const duration = Duration(milliseconds: 450);

  @override
  State<Appear> createState() => _AppearState();
}

class _AppearState extends State<Appear> with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: Appear.duration,
    value: widget.animate ? 0 : 1,
  );
  late final Animation<double> _curve = CurvedAnimation(
    parent: _controller,
    curve: Curves.easeOutCubic,
  );

  @override
  void initState() {
    super.initState();
    if (widget.animate) {
      _controller.forward();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return SizeTransition(
      sizeFactor: _curve,
      alignment: Alignment.topCenter,
      child: FadeTransition(
        opacity: _curve,
        child: SlideTransition(
          position: Tween(
            begin: const Offset(0, -0.08),
            end: Offset.zero,
          ).animate(_curve),
          child: widget.child,
        ),
      ),
    );
  }
}
