import unittest
from unittest.mock import Mock
from asset_session import reserve_cloud_attempt

class CloudReservationTest(unittest.TestCase):
    anchor = "12345678-1234-1234-1234-123456789abc"
    tag = "mirror-" + "a"*40

    def test_success(self):
        query = Mock(return_value=[{"anchor":self.anchor,"tag":self.tag}])
        self.assertTrue(reserve_cloud_attempt(query,self.anchor,self.tag))
        query.assert_called_once()

    def test_duplicate(self):
        query = Mock(return_value=[])
        self.assertFalse(reserve_cloud_attempt(query,self.anchor,self.tag))
        query.assert_called_once()

    def test_lost_response(self):
        query = Mock(side_effect=TimeoutError())
        with self.assertRaises(TimeoutError):
            reserve_cloud_attempt(query,self.anchor,self.tag)
        query.assert_called_once()

    def test_unverified_response(self):
        query = Mock(return_value=[{"anchor":"foreign"}])
        with self.assertRaises(ValueError):
            reserve_cloud_attempt(query,self.anchor,self.tag)
        query.assert_called_once()

    def test_invalid_inputs(self):
        query = Mock()
        for anchor,tag in [("invalid",self.tag),(self.anchor,"invalid")]:
            with self.assertRaises(ValueError):
                reserve_cloud_attempt(query,anchor,tag)
        query.assert_not_called()

if __name__ == "__main__":
    unittest.main()
