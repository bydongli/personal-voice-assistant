package home.daywave
import org.junit.Assert.*
import org.junit.Test

class ActivationTest {
    @Test fun boundaries() {
        assertTrue(matchesWake("hey jarvis today news", "hey jarvis"))
        assertFalse(matchesWake("they jarvis", "hey jarvis"))
        assertFalse(matchesWake("hey jarvison", "hey jarvis"))
        assertFalse(matchesWake("today news", "hey jarvis"))
    }
}
