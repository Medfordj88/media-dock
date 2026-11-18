import json
import subprocess
import unittest
from unittest import mock

from stack_health import DockerState, get_vpn_report, inspect_container, shares_network_namespace
from wallpaper_widget import conky_escape, draw_status


def response(name, *, running=True, health='healthy', network='bridge', ident='1' * 64):
    state = {'Running': running}
    if health is not None:
        state['Health'] = {'Status': health}
    data = [{'Id': ident, 'State': state, 'HostConfig': {'NetworkMode': network}}]
    return subprocess.CompletedProcess(['docker', 'inspect', name], 0, json.dumps(data), '')


class HealthTests(unittest.TestCase):
    def test_healthy_requires_docker_health_not_just_running(self):
        yes = inspect_container('gluetun', lambda *a, **k: response('gluetun', health='healthy'))
        self.assertEqual(yes.color, 'green')
        self.assertEqual(yes.state, 'healthy')
        unknown = inspect_container('gluetun', lambda *a, **k: response('gluetun', health=None))
        self.assertEqual(unknown.color, 'amber')
        self.assertEqual(unknown.state, 'unverified')

    def test_unhealthy_and_stopped_are_red(self):
        failed = inspect_container('gluetun', lambda *a, **k: response('gluetun', health='unhealthy'))
        stopped = inspect_container('gluetun', lambda *a, **k: response('gluetun', running=False))
        self.assertEqual(failed.color, 'red')
        self.assertEqual(stopped.color, 'red')

    def test_starting_is_amber(self):
        status = inspect_container('gluetun', lambda *a, **k: response('gluetun', health='starting'))
        self.assertEqual(status.color, 'amber')

    def test_docker_permission_denied_means_unknown_not_down(self):
        failed = lambda *a, **k: subprocess.CompletedProcess([], 1, '', 'permission denied')
        state = inspect_container('gluetun', failed)
        self.assertEqual(state.state, 'unverified')

    def test_missing_container_is_down(self):
        failed = lambda *a, **k: subprocess.CompletedProcess([], 1, '', 'Error: No such object: gluetun')
        self.assertEqual(inspect_container('gluetun', failed).state, 'stopped')

    def test_network_namespace_strict_match(self):
        vpn = DockerState('gluetun', 'healthy', '', 'a' * 64)
        qbit = DockerState('qbittorrent', 'unverified', '', 'b' * 64, 'container:' + 'a' * 64)
        self.assertIs(shares_network_namespace(qbit, vpn), True)
        self.assertIs(shares_network_namespace(DockerState('q', 'unverified', '', 'b', 'bridge'), vpn), False)
        self.assertIs(shares_network_namespace(DockerState('q', 'unverified', ''), vpn), None)

    def test_report_route_verified_only_for_shared_namespace(self):
        def fake(args, **kwargs):
            name = args[-1]
            if name == 'gluetun':
                return response(name, ident='a' * 64)
            return response(name, health=None, network='container:' + 'a' * 64, ident='b' * 64)
        report = get_vpn_report(runner=fake)
        self.assertEqual(report['vpn'].state, 'healthy')
        self.assertTrue(report['torrent_vpn_route'])

    def test_wallpaper_strings_are_safe(self):
        escaped = conky_escape('a${exec rm stuff}\nnext')
        self.assertNotIn('$', escaped)
        self.assertNotIn('{', escaped)
        self.assertNotIn('\n', escaped)
        self.assertIn('6DDDAB', draw_status('green', 'Gluetun', 'HEALTHY'))
        self.assertIn('FA858A', draw_status('red', 'Gluetun', 'VPN DOWN'))


if __name__ == '__main__':
    unittest.main()
