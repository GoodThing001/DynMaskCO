            auto farther_first = [&](const Slot& a, const Slot& b) { return distance_order(b, a); };
            std::make_heap(slots.begin(), slots.end(), farther_first);
            const Slot* first = nullptr;
            bool protected_slot = false;
            auto remaining = slots.end();
            while (remaining != slots.begin()) {
                if (first && slots.front().detour > first->detour) break;
                std::pop_heap(slots.begin(), remaining, farther_first);
                const Slot& s = *--remaining;
