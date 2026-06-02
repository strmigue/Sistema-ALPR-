import React from 'react';
import { NavigationContainer } from '@react-navigation/native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { Ionicons } from '@expo/vector-icons';

// Importamos las pantallas
import VerifyScreen from './screens/VerifyScreen';
import RegisterScreen from './screens/RegisterScreen';

const Tab = createBottomTabNavigator();

const TAB_ICONS = {
  Verificar: {
    active: 'scan-circle',
    inactive: 'scan-circle-outline',
  },
  Registrar: {
    active: 'add-circle',
    inactive: 'add-circle-outline',
  },
};

const screenOptions = ({ route }) => ({
  tabBarIcon: ({ focused, color, size }) => {
    const iconName = TAB_ICONS[route.name][focused ? 'active' : 'inactive'];
    return <Ionicons name={iconName} size={size} color={color} />;
  },
  tabBarActiveTintColor: '#004990',
  tabBarInactiveTintColor: 'gray',
  headerStyle: { backgroundColor: '#004990' },
  headerTintColor: '#fff',
  headerTitleStyle: { fontWeight: 'bold' },
});

export default function App() {
  return (
    <NavigationContainer>
      <Tab.Navigator screenOptions={screenOptions}>
        <Tab.Screen name="Verificar" component={VerifyScreen} />
        <Tab.Screen name="Registrar" component={RegisterScreen} />
      </Tab.Navigator>
    </NavigationContainer>
  );
}