const API_BASE = "http://localhost:8000";

// Track processed tabs to prevent duplicate processing
const processedTabs = new Set();

// Clear processed tabs on extension reload
chrome.runtime.onStartup.addListener(() => {
  processedTabs.clear();
});

// WHY alarms?
// Service workers in MV3 sleep after 30 seconds.
// Alarms wake them up periodically to check pending count.
// Create the alarm only on install/startup to avoid "alarm already exists" errors.
chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create("checkPending", { periodInMinutes: 1 });
  updateBadge();
});

chrome.runtime.onStartup.addListener(() => {
  // Re-create alarm in case it was cleared (alarms don't survive browser restarts)
  chrome.alarms.get("checkPending", (alarm) => {
    if (!alarm) {
      chrome.alarms.create("checkPending", { periodInMinutes: 1 });
    }
  });
  updateBadge();
});

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name === "checkPending") {
    await updateBadge();
  }
});

// ===== AUTHENTICATION MONITORING =====
// Monitor tab updates to detect OAuth callback
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  console.log('Tab updated:', tabId, changeInfo.status, tab.url);
  
  // Check if tab has finished loading and contains our callback URL
  if (changeInfo.status === 'complete' && tab.url) {
    console.log('Tab complete, checking URL:', tab.url);
    
    if (tab.url.includes('/auth/google/callback')) {
      // Skip if already processed this tab
      if (processedTabs.has(tabId)) {
        console.log('Tab already processed, skipping:', tabId);
        return;
      }
      
      console.log('Detected OAuth callback, extracting user data...');
      processedTabs.add(tabId);
      
      try {
        // First try to get the response content from the tab
        setTimeout(async () => {
          try {
            // Try to read the JSON response from the tab content
            const results = await chrome.scripting.executeScript({
              target: { tabId: tabId },
              func: () => {
                console.log('Looking for JSON in page...');
                // Try to get JSON from page content - look for any text that looks like JSON
                const allText = document.body.innerText;
                console.log('Page text:', allText);
                
                // Try to find JSON in the text
                const jsonMatch = allText.match(/\{[^}]*"id"[^}]*\}/);
                if (jsonMatch) {
                  try {
                    const data = JSON.parse(jsonMatch[0]);
                    if (data.id && data.email) {
                      console.log('Found user data:', data);
                      return data;
                    }
                  } catch (e) {
                    console.log('Failed to parse JSON:', e);
                  }
                }
                
                // Also try pre elements
                const preElements = document.querySelectorAll('pre');
                for (const pre of preElements) {
                  try {
                    const data = JSON.parse(pre.textContent);
                    if (data.id && data.email) {
                      console.log('Found user data in pre:', data);
                      return data;
                    }
                  } catch (e) {
                    // Not valid JSON, continue
                  }
                }
                
                console.log('No user data found');
                return null;
              }
            });

            console.log('Tab content results:', results);

            if (results && results[0] && results[0].result) {
              const userData = results[0].result;
              console.log('User data extracted from tab:', userData);
              
              // Store user data in chrome.storage.local
              await chrome.storage.local.set({ 
                user: userData,
                loginTime: Date.now().toString()
              });
              console.log('User data stored in chrome.storage.local');
              
              // Send message to popup to refresh
              try {
                chrome.runtime.sendMessage({
                  type: 'AUTH_SUCCESS',
                  user: userData
                }).then(() => {
                  console.log('Message sent successfully to popup');
                }).catch(e => {
                  console.log('Could not send message to popup (popup might be closed):', e);
                  // Try to open the extension popup automatically
                  chrome.action.openPopup().then(() => {
                    console.log('Extension popup opened automatically');
                  }).catch(e2 => {
                    console.log('Could not open popup automatically:', e2);
                  });
                });
              } catch (e) {
                console.log('Error sending message:', e);
                // Try to open popup as fallback
                chrome.action.openPopup().then(() => {
                  console.log('Extension popup opened as fallback');
                }).catch(e2 => {
                  console.log('Could not open popup as fallback:', e2);
                });
              }
              
              // Close the auth tab
              try {
                await chrome.tabs.remove(tabId);
                console.log('Auth tab closed successfully');
              } catch (e) {
                console.log('Error closing auth tab:', e);
              }
              return;
            } else {
              console.log('No user data found in results, results:', results);
            }
          } catch (e) {
            console.log('Could not extract from tab, error:', e);
          }
        }, 2000); // Increased timeout
      } catch (error) {
        console.error('Failed to extract user data from auth callback:', error);
      }
    }
  }
});

// Also monitor tab creation for debugging
chrome.tabs.onCreated.addListener((tab) => {
  console.log('Tab created:', tab.id, tab.url);
});

async function updateBadge() {
  try {
    const stored = await chrome.storage.local.get(["user"]);
    console.log('Update badge - stored user:', stored.user);
    
    if (!stored.user) {
      console.log('No user found, clearing badge');
      chrome.action.setBadgeText({ text: "" });
      return;
    }

    const res = await fetch(`${API_BASE}/emails/dashboard/${stored.user.id}`);
    const data = await res.json();
    const count = data.pending_count || 0;

    if (count > 0) {
      // WHY red badge?
      // Red = attention needed. User sees it on the toolbar.
      chrome.action.setBadgeText({ text: String(count) });
      chrome.action.setBadgeBackgroundColor({ color: "#ef4444" });
    } else {
      // WHY clear badge?
      // No pending emails = no badge = clean toolbar.
      chrome.action.setBadgeText({ text: "" });
    }
  } catch (err) {
    console.error('Badge update error:', err);
    // Server not running — clear badge silently
    chrome.action.setBadgeText({ text: "" });
  }
}